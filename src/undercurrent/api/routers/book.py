"""Book integrity GETs."""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.engine import Connection

from undercurrent.api.deps import DuplicateRunsError, db_conn, raise_duplicate_http, resolve_run
from undercurrent.api.envelope import wrap
from undercurrent.api.json_fmt import normalize_tree
from undercurrent.store import queries as q

router = APIRouter(tags=["book"])
_AT_RE = re.compile(r"^[0-2][0-9]:[0-5][0-9]$")


@router.get("/book/{session_date}")
def book_day(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
    at: Annotated[str, Query(description="Slot HH:MM Asia/Ho_Chi_Minh")],
    config_hash: str | None = None,
    whole_day: Annotated[bool, Query()] = False,
) -> dict[str, Any]:
    if not _AT_RE.match(at):
        raise HTTPException(status_code=422, detail="at must be HH:MM")
    try:
        resolved = resolve_run(conn, session_date=session_date, engine_config_hash=config_hash)
    except DuplicateRunsError as exc:
        raise_duplicate_http(exc)
        raise
    if resolved.quality == "NO_DATA":
        from undercurrent.api.quick_read import book_quick_read

        empty = {"at": at, "ranking": [], "events": [], "STALE_BOOK_totals": 0}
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
    )
    from undercurrent.api.quick_read import book_quick_read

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
              AND kind IN ('PULL', 'WALL', 'SWEEP')
            ORDER BY ts ASC
            LIMIT 2000
            """
        ),
        {"d": session_date, "h": resolved.engine_config_hash, "s": sym},
    ).mappings().all()
    stale = conn.execute(
        text(
            """
            SELECT date_trunc('minute', ts) AS t, COUNT(*)::int AS n
            FROM analytics.alert
            WHERE session_date = :d AND config_hash = :h AND symbol = :s
              AND alert_type = 'STALE_BOOK'
            GROUP BY 1
            ORDER BY 1
            """
        ),
        {"d": session_date, "h": resolved.engine_config_hash, "s": sym},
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


@router.get("/book/events/{event_id}")
def book_event(
    event_id: int,
    conn: Annotated[Connection, Depends(db_conn)],
    config_hash: str | None = None,
) -> dict[str, Any]:
    row = q.book_event_detail(conn, event_id=event_id, config_hash=config_hash)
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
