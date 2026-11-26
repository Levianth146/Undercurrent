"""Book integrity GETs."""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import DuplicateRunsError, db_conn, raise_duplicate_http, resolve_run
from undercurrent.api.envelope import wrap
from undercurrent.api.json_fmt import normalize_tree
from undercurrent.store import queries as q

router = APIRouter(tags=["book"])
_AT_RE = re.compile(r"^[0-2][0-9]:[0-5][0-9]$")
_TERRAIN_LEVEL_OFFSETS = (-3, -2, -1, 1, 2, 3)


def _terrain_qty_prices(row: dict[str, Any]) -> tuple[list[int], list[str | None]]:
    """L3 visible qty and prices for level_offsets -3..-1 (bids) and +1..+3 (asks)."""
    qty: list[int] = []
    prices: list[str | None] = []
    for level in (3, 2, 1):
        qv = row.get(f"bid_qty_{level}")
        px = row.get(f"bid_px_{level}")
        qty.append(int(qv) if qv is not None else 0)
        prices.append(str(int(px)) if px is not None else None)
    for level in (1, 2, 3):
        qv = row.get(f"ask_qty_{level}")
        px = row.get(f"ask_px_{level}")
        qty.append(int(qv) if qv is not None else 0)
        prices.append(str(int(px)) if px is not None else None)
    return qty, prices


@router.get("/book/{session_date}")
def book_day(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
    at: Annotated[str, Query(description="Slot HH:MM Asia/Ho_Chi_Minh")],
    config_hash: str | None = None,
    whole_day: Annotated[bool, Query()] = False,
    kinds: Annotated[
        str | None,
        Query(description="Comma-separated event kinds, e.g. PULL,REPRICE"),
    ] = None,
) -> dict[str, Any]:
    if not _AT_RE.match(at):
        raise HTTPException(status_code=422, detail="at must be HH:MM")
    try:
        resolved = resolve_run(conn, session_date=session_date, engine_config_hash=config_hash)
    except DuplicateRunsError as exc:
        raise_duplicate_http(exc)
        raise
    kind_set = {
        k.strip().upper()
        for k in (kinds or "PULL,REPRICE").split(",")
        if k.strip()
    }
    if resolved.quality == "NO_DATA":
        from undercurrent.api.quick_read import book_quick_read

        empty = {
            "at": at,
            "ranking": [],
            "events": [],
            "day_pulls": [],
            "events_from": "slot",
            "STALE_BOOK_totals": 0,
        }
        empty["quick_read"] = book_quick_read(empty, quality="NO_DATA")
        return wrap(
            empty,
            data_as_of=None,
            mode=resolved.mode,
            source="NEO",
            quality="NO_DATA",
            engine_config_hash=resolved.engine_config_hash,
            stage_hint=resolved.stage_hint,
        )
    payload = q.book_day(
        conn,
        session_date=session_date,
        config_hash=resolved.engine_config_hash or "",
        run_id=resolved.run_id,
        at=at,
        whole_day=whole_day,
        kinds=kind_set or None,
    )
    from undercurrent.api.insight.direction import enrich_book_payload_explains
    from undercurrent.api.quick_read import book_quick_read

    payload = enrich_book_payload_explains(dict(payload))
    events = payload.get("events") or []
    last_ts = events[-1]["ts"] if events else None
    payload["quick_read"] = book_quick_read(
        payload, quality=resolved.quality, dq_flags=resolved.dq_flags
    )
    return wrap(
        normalize_tree(payload),
        data_as_of=last_ts,
        mode=resolved.mode,
        source="NEO",
        quality=resolved.quality,
        run_id=resolved.run_id,
        engine_config_hash=resolved.engine_config_hash,
        stage_hint=resolved.stage_hint,
        dq_flags=resolved.dq_flags,
    )


@router.get("/book/{session_date}/timeline")
def book_timeline(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
    symbol: Annotated[str, Query(min_length=1)],
    config_hash: str | None = None,
) -> dict[str, Any]:
    """1m last_px + PULL/WALL/SWEEP markers + STALE_BOOK counts per minute."""
    from sqlalchemy import text

    try:
        resolved = resolve_run(conn, session_date=session_date, engine_config_hash=config_hash)
    except DuplicateRunsError as exc:
        raise_duplicate_http(exc)
        raise
    sym = symbol.upper()
    if resolved.quality == "NO_DATA" or not resolved.engine_config_hash:
        return wrap(
            {"symbol": sym, "bars": [], "markers": [], "stale_by_minute": []},
            data_as_of=None,
            mode=resolved.mode,
            source="NEO",
            quality="NO_DATA",
            engine_config_hash=resolved.engine_config_hash,
            stage_hint=resolved.stage_hint,
        )
    bars, _ = q.bars_1m(
        conn,
        session_date=session_date,
        config_hash=resolved.engine_config_hash,
        symbol=sym,
        limit=500,
    )
    markers = conn.execute(
        text(
            """
            SELECT event_id, ts, kind, side, price, qty, details
            FROM analytics.book_event
            WHERE session_date = :d AND config_hash = :h AND symbol = :s
              AND kind IN ('PULL', 'REPRICE', 'MULTI_LEVEL_PULL', 'WALL', 'SWEEP')
            ORDER BY ts ASC
            LIMIT 2000
            """
        ),
        {"d": session_date, "h": resolved.engine_config_hash, "s": sym},
    ).mappings().all()
    # STALE_BOOK/min from silver L3 A→B→A within 1s (FORMULAS §B8a); not alert rows.
    stale = conn.execute(
        text(
            """
            WITH ordered AS (
              SELECT exchange_ts,
                     bid_px_1, bid_qty_1, bid_px_2, bid_qty_2, bid_px_3, bid_qty_3,
                     ask_px_1, ask_qty_1, ask_px_2, ask_qty_2, ask_px_3, ask_qty_3,
                     lag(exchange_ts) OVER w AS prev_ts,
                     lag(bid_px_1) OVER w AS p_b1, lag(bid_qty_1) OVER w AS p_bq1,
                     lag(bid_px_2) OVER w AS p_b2, lag(bid_qty_2) OVER w AS p_bq2,
                     lag(bid_px_3) OVER w AS p_b3, lag(bid_qty_3) OVER w AS p_bq3,
                     lag(ask_px_1) OVER w AS p_a1, lag(ask_qty_1) OVER w AS p_aq1,
                     lag(ask_px_2) OVER w AS p_a2, lag(ask_qty_2) OVER w AS p_aq2,
                     lag(ask_px_3) OVER w AS p_a3, lag(ask_qty_3) OVER w AS p_aq3,
                     lead(exchange_ts) OVER w AS next_ts,
                     lead(bid_px_1) OVER w AS n_b1, lead(bid_qty_1) OVER w AS n_bq1,
                     lead(bid_px_2) OVER w AS n_b2, lead(bid_qty_2) OVER w AS n_bq2,
                     lead(bid_px_3) OVER w AS n_b3, lead(bid_qty_3) OVER w AS n_bq3,
                     lead(ask_px_1) OVER w AS n_a1, lead(ask_qty_1) OVER w AS n_aq1,
                     lead(ask_px_2) OVER w AS n_a2, lead(ask_qty_2) OVER w AS n_aq2,
                     lead(ask_px_3) OVER w AS n_a3, lead(ask_qty_3) OVER w AS n_aq3
              FROM mkt.quote_snapshot
              WHERE session_date = :d AND symbol = :s
              WINDOW w AS (ORDER BY exchange_ts)
            )
            SELECT date_trunc('minute', exchange_ts) AS t, COUNT(*)::int AS n
            FROM ordered
            WHERE prev_ts IS NOT NULL AND next_ts IS NOT NULL
              AND extract(epoch from (next_ts - prev_ts)) BETWEEN 0 AND 1
              AND (p_b1, p_bq1, p_b2, p_bq2, p_b3, p_bq3,
                   p_a1, p_aq1, p_a2, p_aq2, p_a3, p_aq3)
                IS NOT DISTINCT FROM
                  (n_b1, n_bq1, n_b2, n_bq2, n_b3, n_bq3,
                   n_a1, n_aq1, n_a2, n_aq2, n_a3, n_aq3)
              AND (p_b1, p_bq1, p_b2, p_bq2, p_b3, p_bq3,
                   p_a1, p_aq1, p_a2, p_aq2, p_a3, p_aq3)
                IS DISTINCT FROM
                  (bid_px_1, bid_qty_1, bid_px_2, bid_qty_2, bid_px_3, bid_qty_3,
                   ask_px_1, ask_qty_1, ask_px_2, ask_qty_2, ask_px_3, ask_qty_3)
            GROUP BY 1
            ORDER BY 1
            """
        ),
        {"d": session_date, "s": sym},
    ).mappings().all()
    payload = {
        "symbol": sym,
        "bars": list(bars),
        "markers": [dict(m) for m in markers],
        "stale_by_minute": [{"ts": r["t"], "n": int(r["n"])} for r in stale],
    }
    last = bars[-1]["bar_end"] if bars else None
    return wrap(
        normalize_tree(payload),
        data_as_of=last,
        mode=resolved.mode,
        source="NEO",
        quality=resolved.quality,
        run_id=resolved.run_id,
        engine_config_hash=resolved.engine_config_hash,
        stage_hint=resolved.stage_hint,
        dq_flags=resolved.dq_flags,
    )


@router.get("/book/{session_date}/terrain")
def book_terrain(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
    symbol: Annotated[str, Query(min_length=1)],
    config_hash: str | None = None,
) -> dict[str, Any]:
    """Minute L3 depth grid from silver quote_snapshot (last snap per minute)."""
    try:
        resolved = resolve_run(conn, session_date=session_date, engine_config_hash=config_hash)
    except DuplicateRunsError as exc:
        raise_duplicate_http(exc)
        raise
    sym = symbol.upper()
    empty = {
        "symbol": sym,
        "times": [],
        "level_offsets": list(_TERRAIN_LEVEL_OFFSETS),
        "qty": [],
        "prices": [],
        "markers": [],
    }
    result = conn.execution_options(stream_results=True).execute(
        text(
            """
            SELECT DISTINCT ON (date_trunc('minute', exchange_ts))
                   date_trunc('minute', exchange_ts) AS t,
                   exchange_ts,
                   bid_px_1, bid_qty_1, bid_px_2, bid_qty_2, bid_px_3, bid_qty_3,
                   ask_px_1, ask_qty_1, ask_px_2, ask_qty_2, ask_px_3, ask_qty_3
            FROM mkt.quote_snapshot
            WHERE session_date = :d AND symbol = :s
            ORDER BY date_trunc('minute', exchange_ts), exchange_ts DESC
            """
        ),
        {"d": session_date, "s": sym},
    )
    times: list[Any] = []
    qty_grid: list[list[int]] = []
    price_grid: list[list[str | None]] = []
    batch = result.mappings().fetchmany(1000)
    while batch:
        for row in batch:
            snap = dict(row)
            times.append(snap["t"])
            q_row, p_row = _terrain_qty_prices(snap)
            qty_grid.append(q_row)
            price_grid.append(p_row)
        if len(batch) < 1000:
            break
        batch = result.mappings().fetchmany(1000)

    quality: Literal["OK", "NO_DATA"] = "OK" if times else "NO_DATA"
    markers: list[dict[str, Any]] = []
    if times and resolved.engine_config_hash:
        marker_rows = conn.execute(
            text(
                """
                SELECT event_id, ts, kind, side, price, qty
                FROM analytics.book_event
                WHERE session_date = :d AND config_hash = :h AND symbol = :s
                  AND kind IN ('PULL', 'REPRICE', 'MULTI_LEVEL_PULL', 'WALL')
                ORDER BY ts ASC
                LIMIT 2000
                """
            ),
            {"d": session_date, "h": resolved.engine_config_hash, "s": sym},
        ).mappings().all()
        markers = [dict(m) for m in marker_rows]

    payload = {
        **empty,
        "times": times,
        "qty": qty_grid,
        "prices": price_grid,
        "markers": markers,
    }
    last_ts = times[-1] if times else None
    return wrap(
        normalize_tree(payload),
        data_as_of=last_ts,
        mode=resolved.mode,
        source="NEO",
        quality=quality,
        run_id=resolved.run_id,
        engine_config_hash=resolved.engine_config_hash,
        stage_hint=resolved.stage_hint,
        dq_flags=resolved.dq_flags,
    )


@router.get("/book/events/{event_id}")
def book_event(
    event_id: int,
    conn: Annotated[Connection, Depends(db_conn)],
    config_hash: str | None = None,
) -> dict[str, Any]:
    from undercurrent.execution.integrity import active_engine_config_hash

    # Default to current engine config so stale v2/v3 event_ids do not surface.
    chash = config_hash or active_engine_config_hash()
    row = q.book_event_detail(conn, event_id=event_id, config_hash=chash)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown event_id")
    details = row.get("details")
    if isinstance(details, str):
        import json

        try:
            details = json.loads(details)
        except json.JSONDecodeError:
            details = {}
    if not isinstance(details, dict):
        details = {}
    books = q.book_event_l3_books(conn, event={**row, "details": details})
    # Prefer silver L3 snaps; fall back to any books embedded in details.
    before = books.get("book_before") or details.get("book_before") or details.get("before")
    after = books.get("book_after") or details.get("book_after") or details.get("after")
    data = normalize_tree(
        {
            **row,
            "details": details,
            "book_before": before,
            "book_after": after,
            "book_pre_t1": books.get("book_pre_t1"),
            "snap_t0_ts": books.get("snap_t0_ts"),
            "snap_pre_t1_ts": books.get("snap_pre_t1_ts"),
            "snap_t1_ts": books.get("snap_t1_ts"),
        }
    )
    return wrap(
        data,
        data_as_of=row.get("ts"),
        mode="REPLAY",
        source="NEO",
        quality="OK",
        run_id=str(row.get("run_id")) if row.get("run_id") else None,
        engine_config_hash=str(row.get("config_hash")) if row.get("config_hash") else None,
    )
