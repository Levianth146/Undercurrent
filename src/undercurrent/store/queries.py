"""Read-only SQL helpers for the F008 API (bound parameters only)."""

from __future__ import annotations

import base64
import json
from datetime import date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.ops.stage_run import get_stage_run


def db_ping(conn: Connection) -> bool:
    try:
        conn.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001
        return False


def _dq_rollup(conn: Connection, session_date: date) -> dict[str, Any]:
    rows = conn.execute(
        text(
            """
            SELECT severity, COUNT(*)::int AS n
            FROM ops.dq_issue
            WHERE session_date = :d
            GROUP BY severity
            """
        ),
        {"d": session_date},
    ).mappings().all()
    by_sev = {str(r["severity"]): int(r["n"]) for r in rows}
    return {"by_severity": by_sev, "total": sum(by_sev.values())}


def list_session_summaries(
    conn: Connection, *, limit: int = 100, cursor: str | None = None
) -> tuple[list[dict[str, Any]], str | None]:
    """Sessions that appear in ops.stage_run, newest first."""
    after = date.fromisoformat(cursor) if cursor else date.max
    rows = conn.execute(
        text(
            """
            SELECT session_date FROM ops.stage_run
            WHERE session_date < :after
            GROUP BY session_date
            ORDER BY session_date DESC
            LIMIT :lim
            """
        ),
        {"after": after, "lim": limit + 1},
    ).fetchall()
    dates = [r[0] for r in rows]
    next_c = None
    if len(dates) > limit:
        dates = dates[:limit]
        next_c = dates[-1].isoformat()
    out: list[dict[str, Any]] = []
    for d in dates:
        statuses: dict[str, str] = {}
        stage_rows: dict[str, dict[str, Any] | None] = {}
        for stage in ("ssi", "ingest", "engine"):
            row = get_stage_run(conn, session_date=d, stage=stage)
            stage_rows[stage] = row
            statuses[stage] = str(row["status"]) if row else "missing"
        complete = all(statuses[s] == "ok" for s in ("ssi", "ingest", "engine"))
        dq = _dq_rollup(conn, d)
        # Session quality: never map a recorded engine failure to NO_DATA.
        # skipped/dirty → PENDING_RERUN (not DEGRADED). DEGRADED = real DQ only.
        quality_reason: str | None = None
        eng_row = stage_rows.get("engine")
        eng_fp = ""
        if eng_row and eng_row.get("input_fingerprint") is not None:
            eng_fp = str(eng_row.get("input_fingerprint") or "")
        dirty_fp = eng_fp.startswith("DIRTY:")
        if complete:
            # Stages ok — DEGRADED only when DQ rollup reports real ERROR/CRITICAL.
            by_sev = (dq or {}).get("by_severity") or {}
            dq_err = int(by_sev.get("ERROR") or by_sev.get("error") or 0) + int(
                by_sev.get("CRITICAL") or by_sev.get("critical") or 0
            )
            if dq_err > 0:
                quality = "DEGRADED"
                quality_reason = f"dq errors={dq_err}"
            else:
                quality = "OK"
        elif statuses.get("engine") == "error":
            quality = "FAILED"
            oh = eng_row.get("output_hashes") if eng_row else None
            if isinstance(oh, dict) and oh.get("error"):
                quality_reason = str(oh["error"])
            else:
                quality_reason = "engine stage_run status=error"
        elif statuses.get("engine") == "skipped" or dirty_fp:
            quality = "PENDING_RERUN"
            bad = [f"{s}={statuses[s]}" for s in ("ssi", "ingest", "engine") if statuses[s] != "ok"]
            if dirty_fp:
                bad.append("fingerprint=DIRTY")
            quality_reason = "; ".join(bad) if bad else "engine skipped (dirty)"
        elif statuses.get("engine") == "running":
            quality = "PENDING_RERUN"
            quality_reason = "engine running"
        elif statuses.get("engine") == "ok":
            # Engine finished but SSI/ingest incomplete — treat as re-run pending, not DQ.
            quality = "PENDING_RERUN"
            bad = [f"{s}={statuses[s]}" for s in ("ssi", "ingest") if statuses[s] != "ok"]
            quality_reason = (
                "; ".join(bad) if bad else "upstream stage incomplete"
            )
        elif any(statuses[s] not in ("ok", "missing") for s in ("ssi", "ingest", "engine")):
            quality = "PENDING_RERUN"
            bad = [f"{s}={statuses[s]}" for s in ("ssi", "ingest", "engine") if statuses[s] != "ok"]
            quality_reason = "; ".join(bad) if bad else "stage not ok"
        else:
            quality = "NO_DATA"
        item: dict[str, Any] = {
            "session_date": d.isoformat(),
            "ssi": statuses["ssi"],
            "ingest": statuses["ingest"],
            "engine": statuses["engine"],
            "complete": complete,
            "quality": quality,
            "dq": dq,
        }
        if quality_reason:
            item["quality_reason"] = quality_reason
        out.append(item)
    return out, next_c


def latest_complete_session_date(conn: Connection) -> date | None:
    rows = conn.execute(
        text(
            """
            SELECT session_date FROM ops.stage_run
            GROUP BY session_date
            ORDER BY session_date DESC
            """
        )
    ).fetchall()
    for (d,) in rows:
        ok = True
        for stage in ("ssi", "ingest", "engine"):
            row = get_stage_run(conn, session_date=d, stage=stage)
            if not row or row["status"] != "ok":
                ok = False
                break
        if ok:
            assert isinstance(d, date)
            return d
    return None


def encode_cursor(payload: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode()).decode()


def decode_cursor(cursor: str | None) -> dict[str, Any] | None:
    if not cursor:
        return None
    try:
        raw: Any = json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())
    except (ValueError, json.JSONDecodeError):
        return None
    return raw if isinstance(raw, dict) else None


def foreign_ranking(
    conn: Connection,
    *,
    session_date: date,
    config_hash: str,
    at_minute: str | None,
    limit: int = 100,
) -> tuple[list[dict[str, Any]], datetime]:
    """§A11 ranking at clock slot — same order/content as reports/foreign/<date>.md.

    Returns ``(rows, data_as_of)``. ``at_minute`` defaults to last metric ts of the day
    when omitted.
    """
    from zoneinfo import ZoneInfo

    from undercurrent.analytics.foreign_ranking import ranking_at

    hcm = ZoneInfo("Asia/Ho_Chi_Minh")
    if at_minute:
        hh, mm = at_minute.split(":")
        as_of = datetime(
            session_date.year,
            session_date.month,
            session_date.day,
            int(hh),
            int(mm),
            tzinfo=hcm,
        )
    else:
        last = conn.execute(
            text(
                """
                SELECT MAX(ts) FROM analytics.metric
                WHERE session_date = :d AND config_hash = :h AND name LIKE 'A.%'
                """
            ),
            {"d": session_date, "h": config_hash},
        ).scalar()
        if last is None:
            return [], datetime(
                session_date.year, session_date.month, session_date.day, tzinfo=hcm
            )
        as_of = last if getattr(last, "tzinfo", None) else last.replace(tzinfo=hcm)

    rows = ranking_at(
        conn,
        session_date=session_date,
        as_of=as_of,
        config_hash=config_hash,
        limit=limit,
    )
    return rows, as_of


def foreign_series(
    conn: Connection,
    *,
    session_date: date,
    config_hash: str,
    symbol: str,
    limit: int = 500,
    cursor: str | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Full-session 1-minute pivoted series: foreign_net (ΔNFV VND), S+/S−, alert.

    Raw A.* metric rows are pivoted per minute so the chart gets one point per bar
    across the continuous session (not a flat page of mixed metric names).
    ``cursor`` / ``limit`` page by minute timestamp when needed.
    """
    _ = cursor  # full-session payload is small (≤ ~300 minutes); paging unused
    params: dict[str, Any] = {
        "d": session_date,
        "h": config_hash,
        "s": symbol.upper(),
        # Continuous session ≈ 270 one-minute bars; never truncate below that
        "lim": max(300, min(limit, 1000)),
    }
    rows = conn.execute(
        text(
            """
            WITH bars AS (
              SELECT date_trunc('minute', ts) AS minute,
                     max(value) FILTER (WHERE name = 'A.dnfv') AS foreign_net,
                     max(value) FILTER (WHERE name = 'A.cusum_pos') AS s_pos,
                     max(value) FILTER (WHERE name = 'A.cusum_neg') AS s_neg
              FROM analytics.metric
              WHERE session_date = :d
                AND config_hash = :h
                AND symbol = :s
                AND name IN ('A.dnfv', 'A.cusum_pos', 'A.cusum_neg')
              GROUP BY 1
              ORDER BY 1
              LIMIT :lim
            ),
            alerts AS (
              SELECT date_trunc('minute', ts) AS minute, true AS alert
              FROM analytics.alert
              WHERE session_date = :d
                AND config_hash = :h
                AND symbol = :s
              GROUP BY 1
            )
            SELECT b.minute AS ts,
                   b.foreign_net,
                   b.s_pos,
                   b.s_neg,
                   coalesce(a.alert, false) AS alert
            FROM bars b
            LEFT JOIN alerts a ON a.minute = b.minute
            ORDER BY b.minute
            """
        ),
        params,
    ).mappings().all()
    items = [dict(r) for r in rows]
    return items, None


def _book_report_stale(
    session_date: date, config_hash: str
) -> tuple[int | None, int | None, int | None, list[dict[str, Any]], bool]:
    """Return (stale_total, stale_symbols, universe_n, report_pulls, diags_empty).

    ``diags_empty`` is True when the report exists but ``pull_diagnostics`` is
    missing/empty — callers should fall back to silver A→B→A when total is 0.
    """
    from pathlib import Path

    path = Path("reports/book") / f"{session_date.isoformat()}.json"
    if not path.is_file():
        return None, None, None, [], True
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, None, None, [], True
    _ = config_hash  # report is the published day artifact
    diags = payload.get("pull_diagnostics") or []
    diags_empty = not bool(diags)
    stale_total: int | None
    if "stale_book_total" in payload:
        stale_total = int(payload.get("stale_book_total") or 0)
    elif diags:
        stale_total = sum(int(d.get("stale_book") or 0) for d in diags)
    else:
        stale_total = None
    stale_syms = (
        sum(1 for d in diags if int(d.get("stale_book") or 0) > 0) if diags else None
    )
    universe_n = len(diags) if diags else None
    pulls = [dict(p) for p in (payload.get("pulls") or []) if isinstance(p, dict)]
    return stale_total, stale_syms, universe_n, pulls, diags_empty


_SILVER_STALE_CACHE: dict[date, tuple[int, int]] = {}


def _silver_stale_book_totals(
    conn: Connection, session_date: date
) -> tuple[int, int]:
    """Count silver L3 A→B→A flickers within 1s (FORMULAS §B8a).

    Returns ``(total_flickers, n_symbols_with_flicker)``. Cached per process —
    the full-session scan is O(quotes) and must not repeat on every book GET.
    """
    cached = _SILVER_STALE_CACHE.get(session_date)
    if cached is not None:
        return cached
    row = conn.execute(
        text(
            """
            WITH ordered AS (
              SELECT exchange_ts, symbol,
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
              WHERE session_date = :d AND symbol ~ '^[A-Z]{3}$'
              WINDOW w AS (PARTITION BY symbol ORDER BY exchange_ts)
            ),
            flickers AS (
              SELECT symbol FROM ordered
              WHERE prev_ts IS NOT NULL AND next_ts IS NOT NULL
                AND extract(epoch from (next_ts - prev_ts)) BETWEEN 0 AND 1
                AND (p_b1,p_bq1,p_b2,p_bq2,p_b3,p_bq3,p_a1,p_aq1,p_a2,p_aq2,p_a3,p_aq3)
                  IS NOT DISTINCT FROM
                    (n_b1,n_bq1,n_b2,n_bq2,n_b3,n_bq3,n_a1,n_aq1,n_a2,n_aq2,n_a3,n_aq3)
                AND (p_b1,p_bq1,p_b2,p_bq2,p_b3,p_bq3,p_a1,p_aq1,p_a2,p_aq2,p_a3,p_aq3)
                  IS DISTINCT FROM
                    (bid_px_1,bid_qty_1,bid_px_2,bid_qty_2,bid_px_3,bid_qty_3,
                     ask_px_1,ask_qty_1,ask_px_2,ask_qty_2,ask_px_3,ask_qty_3)
            )
            SELECT COUNT(*)::int AS n, COUNT(DISTINCT symbol)::int AS n_sym
            FROM flickers
            """
        ),
        {"d": session_date},
    ).mappings().one()
    out = (int(row["n"] or 0), int(row["n_sym"] or 0))
    _SILVER_STALE_CACHE[session_date] = out
    return out


def _book_stale_total(session_date: date, config_hash: str) -> int | None:
    """Prefer reports/book/<date>.json stale_book_total (pull_diagnostics sum)."""
    total, _, _, _, _ = _book_report_stale(session_date, config_hash)
    return total


def book_day(
    conn: Connection,
    *,
    session_date: date,
    config_hash: str,
    run_id: str | None,
    at: str | None = None,
    whole_day: bool = False,
    kinds: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Book day payload; when ``at`` set, include server ranking for that slot.

    Events are filtered to the 5-minute slot window around ``at`` unless
    ``whole_day`` is True (then up to 5000 events for the session).
    ``kinds`` filters server-side (default PULL+REPRICE at the router).
    When the slot has none of the requested kinds, ``events`` falls back to
    the day's PULL/REPRICE list with ``events_from='day'``.
    ``STALE_BOOK_totals`` comes from the published book report when available
    (pull_diagnostics sum), not from analytics.alert.
    """
    from datetime import timedelta
    from zoneinfo import ZoneInfo

    hcm = ZoneInfo("Asia/Ho_Chi_Minh")
    params: dict[str, Any] = {"d": session_date, "h": config_hash}
    run_filter = ""
    if run_id:
        params["r"] = run_id
        run_filter = "AND run_id = :r"
    kind_filter = ""
    if kinds:
        params["kinds"] = list(kinds)
        kind_filter = "AND kind = ANY(:kinds)"

    kind_rows = conn.execute(
        text(
            f"""
            SELECT kind, COUNT(*)::int AS n
            FROM analytics.book_event
            WHERE session_date = :d AND config_hash = :h {run_filter}
            GROUP BY kind
            """
        ),
        params,
    ).mappings().all()
    kind_counts = {str(r["kind"]): int(r["n"]) for r in kind_rows}

    event_sql = f"""
            SELECT event_id, ts, symbol, kind, side, price, qty, details
            FROM analytics.book_event
            WHERE session_date = :d AND config_hash = :h {run_filter}
            {kind_filter}
    """
    if at and not whole_day:
        hh, mm = at.split(":")
        t0 = datetime(
            session_date.year,
            session_date.month,
            session_date.day,
            int(hh),
            int(mm),
            tzinfo=hcm,
        )
        t1 = t0 + timedelta(minutes=5)
        params["t0"] = t0
        params["t1"] = t1
        event_sql += " AND ts >= :t0 AND ts < :t1"
    event_sql += " ORDER BY ts ASC LIMIT 5000"

    events = conn.execute(text(event_sql), params).mappings().all()
    events_from = "slot" if (at and not whole_day) else "day"

    stale_report, stale_syms, universe_n, report_pulls, diags_empty = _book_report_stale(
        session_date, config_hash
    )
    # Prefer published report when pull_diagnostics are present. Empty diags with
    # stale_book_total==0 (e.g. 2026-11-20 after PULL-latch report rewrite) means
    # the counter was not persisted — fall back to silver A→B→A.
    need_silver = stale_report is None or (diags_empty and int(stale_report or 0) == 0)
    if need_silver:
        silver_n, silver_syms = _silver_stale_book_totals(conn, session_date)
        if silver_n > 0:
            stale_total = silver_n
            if stale_syms is None:
                stale_syms = silver_syms
        elif stale_report is None:
            stale = conn.execute(
                text(
                    """
                    SELECT COUNT(*)::int FROM analytics.alert
                    WHERE session_date = :d AND config_hash = :h
                      AND alert_type = 'STALE_BOOK'
                    """
                ),
                params,
            ).scalar()
            stale_total = int(stale or 0)
        else:
            stale_total = int(stale_report or 0)
    else:
        stale_total = int(stale_report or 0)
        # Report total without per-symbol diags → still need silver for symbol count
        if diags_empty and stale_syms is None and stale_total > 0:
            _, silver_syms = _silver_stale_book_totals(conn, session_date)
            stale_syms = silver_syms

    # Module-B alerts for overview feed (PULL/WALL — never SWEEP as alert)
    b_alerts = conn.execute(
        text(
            f"""
            SELECT alert_id, ts, ended_at, symbol, alert_type, severity,
                   explanation, side, module
            FROM analytics.alert
            WHERE session_date = :d AND config_hash = :h {run_filter}
              AND alert_type IN ('PULL', 'WALL', 'LIQUIDITY_TRAP', 'THIN_BOOK',
                                 'PHANTOM_DEPTH')
            ORDER BY ts DESC
            LIMIT 200
            """
        ),
        params,
    ).mappings().all()

    def _unwrap_details(row: dict[str, Any]) -> dict[str, Any]:
        det = row.get("details")
        if isinstance(det, str):
            try:
                parsed = json.loads(det)
                row = {**row, "details": parsed}
            except json.JSONDecodeError:
                pass
        return row

    # Day-scope PULL/REPRICE from DB (report pulls may carry stale event_ids).
    # When ``at`` is set (not whole_day), restrict to ts ≤ slot — no look-ahead.
    day_kinds = kinds or {"PULL", "REPRICE"}
    day_params = {**params, "day_kinds": list(day_kinds)}
    as_of_filter = ""
    as_of_ts: datetime | None = None
    if at and not whole_day:
        hh, mm = at.split(":")
        as_of_ts = datetime(
            session_date.year,
            session_date.month,
            session_date.day,
            int(hh),
            int(mm),
            tzinfo=hcm,
        )
        # Inclusive end of the named minute
        as_of_ts = as_of_ts + timedelta(seconds=59)
        day_params["as_of"] = as_of_ts
        as_of_filter = "AND ts <= :as_of"
    day_rows = conn.execute(
        text(
            f"""
            SELECT event_id, ts, symbol, kind, side, price, qty, details
            FROM analytics.book_event
            WHERE session_date = :d AND config_hash = :h {run_filter}
              AND kind = ANY(:day_kinds)
              {as_of_filter}
            ORDER BY ts ASC
            LIMIT 200
            """
        ),
        day_params,
    ).mappings().all()
    day_pulls: list[dict[str, Any]] = [_unwrap_details(dict(e)) for e in day_rows]
    if not day_pulls and report_pulls:
        # Last resort for quick-read counts only — strip event_id so UI won't 404.
        # Still no look-ahead when ``at`` is set.
        filtered_report = []
        for p in report_pulls:
            if str(p.get("kind") or "PULL").upper() not in day_kinds:
                continue
            if as_of_ts is not None:
                raw_ts = p.get("ts")
                try:
                    from datetime import datetime as _dt

                    pts = (
                        raw_ts
                        if isinstance(raw_ts, _dt)
                        else _dt.fromisoformat(str(raw_ts).replace("Z", "+00:00"))
                    )
                    if pts.tzinfo is None:
                        pts = pts.replace(tzinfo=hcm)
                    if pts > as_of_ts:
                        continue
                except (TypeError, ValueError):
                    continue
            filtered_report.append({**_unwrap_details(p), "event_id": None})
        day_pulls = filtered_report
    # "rút lệnh" = PULL only; REPRICE counted separately ("dời giá")
    pulls_only = [
        e for e in day_pulls if str(e.get("kind") or "").upper() == "PULL"
    ]
    reprices_only = [
        e for e in day_pulls if str(e.get("kind") or "").upper() == "REPRICE"
    ]
    if as_of_ts is not None:
        day_pull_count = len(pulls_only)
        day_reprice_count = len(reprices_only)
    else:
        day_pull_count = int(kind_counts.get("PULL") or 0) or len(pulls_only)
        day_reprice_count = int(kind_counts.get("REPRICE") or 0) or len(reprices_only)

    # Full-session counts (for explicit "Cả phiên:" lines only)
    full_pull_count = int(kind_counts.get("PULL") or 0)
    full_reprice_count = int(kind_counts.get("REPRICE") or 0)

    slot_events = [_unwrap_details(dict(e)) for e in events]
    # Empty slot: fall back to ≤ as_of day list only (never future events)
    if (at and not whole_day) and not slot_events and day_pulls:
        slot_events = day_pulls
        events_from = "day"

    # Alerts: no look-ahead — started_at / ts ≤ as_of
    alert_rows = [dict(a) for a in b_alerts]
    if as_of_ts is not None:
        def _alert_ts(a: dict[str, Any]) -> datetime | None:
            for k in ("started_at", "ts"):
                raw = a.get(k)
                if raw is None:
                    continue
                try:
                    from datetime import datetime as _dt

                    pts = (
                        raw
                        if isinstance(raw, _dt)
                        else _dt.fromisoformat(str(raw).replace("Z", "+00:00"))
                    )
                    if pts.tzinfo is None:
                        pts = pts.replace(tzinfo=hcm)
                    return pts
                except (TypeError, ValueError):
                    continue
            return None

        alert_rows = [
            a
            for a in alert_rows
            if (t := _alert_ts(a)) is not None and t <= as_of_ts
        ]

    out: dict[str, Any] = {
        "events": slot_events,
        "kind_counts": kind_counts,
        "STALE_BOOK_totals": stale_total,
        "STALE_BOOK_symbols": stale_syms,
        "universe_n": universe_n or 30,
        "day_pulls": day_pulls,
        "day_pull_count": day_pull_count,
        "day_reprice_count": day_reprice_count,
        "full_session_pull_count": full_pull_count,
        "full_session_reprice_count": full_reprice_count,
        "events_from": events_from,
        "at": at,
        "whole_day": whole_day,
        "ranking": [],
        "alerts": alert_rows,
    }
    if at:
        from undercurrent.analytics.book_report import build_rankings

        alert_rows_at = conn.execute(
            text(
                f"""
                SELECT alert_id, ts, ended_at, symbol, alert_type, severity,
                       explanation, side
                FROM analytics.alert
                WHERE session_date = :d AND config_hash = :h {run_filter}
                  AND alert_type IN ('LIQUIDITY_TRAP', 'PULL', 'WALL', 'SWEEP',
                                     'THIN_BOOK', 'PHANTOM_DEPTH')
                """
            ),
            params,
        ).mappings().all()
        alerts = [dict(a) for a in alert_rows_at]
        rankings = build_rankings(alerts, session_date=session_date, extra_at=at)
        out["ranking"] = rankings.get(at, [])
        out["rankings_available"] = sorted(rankings.keys())
    return out


def book_event_detail(
    conn: Connection, *, event_id: int, config_hash: str | None = None
) -> dict[str, Any] | None:
    params: dict[str, Any] = {"id": event_id}
    extra = ""
    if config_hash:
        params["h"] = config_hash
        extra = "AND config_hash = :h"
    row = conn.execute(
        text(
            f"""
            SELECT event_id, ts, symbol, kind, side, price, qty, details,
                   session_date, config_hash, run_id
            FROM analytics.book_event
            WHERE event_id = :id {extra}
            LIMIT 1
            """
        ),
        params,
    ).mappings().first()
    return dict(row) if row else None


def _parse_event_ts(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return raw
    if isinstance(raw, str) and raw:
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def _book_sides_from_snap(row: dict[str, Any] | None) -> dict[str, list[dict[str, Any]]]:
    """L1–L3 bid/ask from a quote_snapshot row."""
    if not row:
        return {"bid": [], "ask": []}
    bid: list[dict[str, Any]] = []
    ask: list[dict[str, Any]] = []
    for i in (1, 2, 3):
        bp, bq = row.get(f"bid_px_{i}"), row.get(f"bid_qty_{i}")
        ap, aq = row.get(f"ask_px_{i}"), row.get(f"ask_qty_{i}")
        if bp is not None or bq is not None:
            bid.append({"px": bp, "qty": bq, "level": i})
        if ap is not None or aq is not None:
            ask.append({"px": ap, "qty": aq, "level": i})
    return {"bid": bid, "ask": ask}


def _quote_asof(
    conn: Connection,
    *,
    session_date: date,
    symbol: str,
    ts: datetime,
    before: bool = False,
) -> dict[str, Any] | None:
    """Latest silver quote at or before ``ts`` (strictly before when ``before``)."""
    op = "<" if before else "<="
    row = conn.execute(
        text(
            f"""
            SELECT exchange_ts,
                   bid_px_1, bid_qty_1, bid_px_2, bid_qty_2, bid_px_3, bid_qty_3,
                   ask_px_1, ask_qty_1, ask_px_2, ask_qty_2, ask_px_3, ask_qty_3,
                   bronze_ref
            FROM mkt.quote_snapshot
            WHERE session_date = :d AND symbol = :s
              AND exchange_ts {op} CAST(:ts AS timestamptz)
            ORDER BY exchange_ts DESC
            LIMIT 1
            """
        ),
        {"d": session_date, "s": symbol, "ts": ts},
    ).mappings().first()
    return dict(row) if row else None


def book_event_l3_books(
    conn: Connection, *, event: dict[str, Any]
) -> dict[str, Any]:
    """L3 books at t0, just before t1, and at t1 from silver (quote_snapshot).

    Falls back to empty sides when timestamps or snaps are missing.
    """
    details = event.get("details") or {}
    if isinstance(details, str):
        try:
            details = json.loads(details)
        except json.JSONDecodeError:
            details = {}
    if not isinstance(details, dict):
        details = {}
    t0 = _parse_event_ts(details.get("t0"))
    t1 = _parse_event_ts(details.get("t1") or event.get("ts"))
    session_date = event.get("session_date")
    symbol = str(event.get("symbol") or "")
    empty: dict[str, list[dict[str, Any]]] = {"bid": [], "ask": []}
    out: dict[str, Any] = {
        "book_before": empty,
        "book_pre_t1": empty,
        "book_after": empty,
        "snap_t0_ts": None,
        "snap_pre_t1_ts": None,
        "snap_t1_ts": None,
    }
    if not isinstance(session_date, date) or not symbol or t0 is None or t1 is None:
        return out
    snap_t0 = _quote_asof(conn, session_date=session_date, symbol=symbol, ts=t0)
    snap_pre = _quote_asof(
        conn, session_date=session_date, symbol=symbol, ts=t1, before=True
    )
    snap_t1 = _quote_asof(conn, session_date=session_date, symbol=symbol, ts=t1)
    out["book_before"] = _book_sides_from_snap(snap_t0)
    out["book_pre_t1"] = _book_sides_from_snap(snap_pre)
    out["book_after"] = _book_sides_from_snap(snap_t1)
    if snap_t0:
        out["snap_t0_ts"] = snap_t0.get("exchange_ts")
    if snap_pre:
        out["snap_pre_t1_ts"] = snap_pre.get("exchange_ts")
    if snap_t1:
        out["snap_t1_ts"] = snap_t1.get("exchange_ts")
    return out


def bars_1m(
    conn: Connection,
    *,
    session_date: date,
    config_hash: str,
    symbol: str,
    limit: int = 100,
    cursor: str | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    cur = decode_cursor(cursor) or {}
    after = cur.get("bar_end")
    params: dict[str, Any] = {
        "d": session_date,
        "h": config_hash,
        "s": symbol.upper(),
        "lim": limit + 1,
    }
    extra = ""
    if after:
        params["after"] = after
        extra = "AND bar_end > CAST(:after AS timestamptz)"
    rows = conn.execute(
        text(
            f"""
            SELECT bar_end, symbol, last_px, mid_px, vol, val,
                   f_buy_val, f_sell_val, spread_ticks_twa, obi_twa
            FROM analytics.bar
            WHERE session_date = :d AND config_hash = :h
              AND symbol = :s AND bar_sec = 60
              {extra}
            ORDER BY bar_end ASC
            LIMIT :lim
            """
        ),
        params,
    ).mappings().all()
    items = [dict(r) for r in rows]
    next_c = None
    if len(items) > limit:
        items = items[:limit]
        be = items[-1]["bar_end"]
        if isinstance(be, datetime):
            next_c = encode_cursor({"bar_end": be.isoformat()})
    return items, next_c


def _latency_percentiles_ms(conn: Connection, session_date: date) -> dict[str, float | None]:
    """EXCHANGE→recv latency percentiles (ms) from quote_snapshot sample."""
    rows = conn.execute(
        text(
            """
            SELECT extract(epoch from (recv_ts - exchange_ts)) * 1000 AS ms
            FROM mkt.quote_snapshot
            WHERE session_date = :d
              AND recv_ts IS DISTINCT FROM exchange_ts
            ORDER BY ms
            LIMIT 50000
            """
        ),
        {"d": session_date},
    ).fetchall()
    vals = [float(r[0]) for r in rows if r[0] is not None]
    if not vals:
        return {"p50": None, "p95": None, "p99": None}

    def pct(p: float) -> float:
        if len(vals) == 1:
            return vals[0]
        idx = min(len(vals) - 1, max(0, int(round(p * (len(vals) - 1)))))
        return round(vals[idx], 2)

    return {"p50": pct(0.50), "p95": pct(0.95), "p99": pct(0.99)}


def dq_day_report(conn: Connection, *, session_date: date) -> dict[str, Any] | None:
    n = conn.execute(
        text("SELECT COUNT(*)::int FROM ops.dq_issue WHERE session_date = :d"),
        {"d": session_date},
    ).scalar()
    conn_n = conn.execute(
        text(
            """
            SELECT COUNT(*)::int FROM ops.conn_event
            WHERE ts::date = :d
            """
        ),
        {"d": session_date},
    ).scalar()
    frames = conn.execute(
        text("SELECT COUNT(*)::int FROM mkt.quote_snapshot WHERE session_date = :d"),
        {"d": session_date},
    ).scalar()
    if not n and not conn_n and not frames:
        return None
    issues = conn.execute(
        text(
            """
            SELECT issue_type, severity, COUNT(*)::int AS n
            FROM ops.dq_issue WHERE session_date = :d
            GROUP BY issue_type, severity
            ORDER BY n DESC
            """
        ),
        {"d": session_date},
    ).mappings().all()
    gaps = conn.execute(
        text(
            """
            SELECT COUNT(*)::int FROM ops.dq_issue
            WHERE session_date = :d AND issue_type = 'FEED_GAP'
            """
        ),
        {"d": session_date},
    ).scalar()
    renewals = conn.execute(
        text(
            """
            SELECT COUNT(*)::int FROM ops.dq_issue
            WHERE session_date = :d AND issue_type ILIKE '%TOKEN%'
            """
        ),
        {"d": session_date},
    ).scalar()
    latency = _latency_percentiles_ms(conn, session_date)
    return {
        "coverage": {"dq_issue_rows": int(n or 0), "frames": int(frames or 0)},
        "latency": latency,
        "issues": [dict(r) for r in issues],
        "feed_reliability": {
            "conn_events": int(conn_n or 0),
            "disconnects": int(conn_n or 0),
            "gaps": int(gaps or 0),
        },
        "token_renewals": int(renewals or 0),
        "quality": "OK",
    }


def list_sim_orders(
    conn: Connection, *, limit: int = 100, cursor: str | None = None
) -> tuple[list[dict[str, Any]], str | None]:
    from undercurrent.execution.integrity import active_engine_config_hash

    after_id = int((decode_cursor(cursor) or {}).get("order_id", 0))
    chash = active_engine_config_hash()
    rows = conn.execute(
        text(
            """
            SELECT o.order_id, o.portfolio_id, o.symbol, o.side, o.qty, o.limit_px,
                   o.decision_ts, o.arrival_ts, o.status, o.pretrade, o.tca, o.run_id,
                   o.research_mode, o.gate_overall, o.is_simulated, o.notes,
                   coalesce(f.filled_qty, 0)::bigint AS filled_qty,
                   f.avg_px
            FROM exec.sim_order o
            LEFT JOIN LATERAL (
              SELECT coalesce(sum(qty), 0) AS filled_qty,
                     CASE WHEN sum(qty) > 0
                          THEN sum(px * qty) / sum(qty)
                          ELSE NULL END AS avg_px
              FROM exec.sim_fill
              WHERE order_id = o.order_id AND config_hash = :h
            ) f ON TRUE
            WHERE o.order_id > :after AND o.research_mode = FALSE
            ORDER BY o.order_id ASC
            LIMIT :lim
            """
        ),
        {"after": after_id, "lim": limit + 1, "h": chash},
    ).mappings().all()
    items = [dict(r) for r in rows]
    for it in items:
        if it.get("avg_px") is not None:
            it["avg_px"] = str(it["avg_px"])
        tca = it.get("tca")
        if isinstance(tca, dict):
            it["tca"] = tca

    next_c = None
    if len(items) > limit:
        items = items[:limit]
        next_c = encode_cursor({"order_id": items[-1]["order_id"]})
    return items, next_c


def get_sim_order(conn: Connection, *, order_id: int) -> dict[str, Any] | None:
    from undercurrent.execution.integrity import active_engine_config_hash

    row = conn.execute(
        text("SELECT * FROM exec.sim_order WHERE order_id = :id"),
        {"id": order_id},
    ).mappings().first()
    if not row:
        return None
    chash = active_engine_config_hash()
    n_fills = conn.execute(
        text(
            "SELECT count(*)::int FROM exec.sim_fill "
            "WHERE order_id = :id AND config_hash = :h"
        ),
        {"id": order_id, "h": chash},
    ).scalar()
    out = dict(row)
    # Fills are served by GET /sim/orders/{id}/fills (paginated) — avoid embedding
    # a truncated page in the order payload.
    out["fills"] = []
    out["fills_count"] = int(n_fills or 0)
    tca = out.get("tca")
    if isinstance(tca, dict):
        out["refused_phantom"] = tca.get("PHANTOM_REFUSED") or tca.get("phantom_refused")
    return out


def list_sim_fills(
    conn: Connection,
    *,
    order_id: int,
    limit: int = 2000,
    cursor: str | None = None,
    config_hash: str | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Paginated fills for one order; cursor on (ts, fill_id).

    Defaults to the current engine ``config_hash`` so stale rebuild fills
    (other hashes) do not inflate filled_qty.
    """
    from undercurrent.execution.integrity import active_engine_config_hash

    cur = decode_cursor(cursor) or {}
    after_ts = cur.get("ts")
    after_id = int(cur.get("fill_id") or 0)
    chash = config_hash or active_engine_config_hash()
    params: dict[str, Any] = {"oid": order_id, "lim": limit + 1, "h": chash}
    extra = ""
    if after_ts:
        params["ats"] = after_ts
        params["aid"] = after_id
        extra = """
          AND (ts > CAST(:ats AS timestamptz)
               OR (ts = CAST(:ats AS timestamptz) AND fill_id > :aid))
        """
    rows = conn.execute(
        text(
            f"""
            SELECT fill_id, ts, px, qty, fee_vnd, config_hash
            FROM exec.sim_fill
            WHERE order_id = :oid AND config_hash = :h
            {extra}
            ORDER BY ts ASC, fill_id ASC
            LIMIT :lim
            """
        ),
        params,
    ).mappings().all()
    items = [dict(r) for r in rows]
    next_c = None
    if len(items) > limit:
        items = items[:limit]
        last = items[-1]
        ts = last.get("ts")
        ts_s = ts.isoformat() if isinstance(ts, datetime) else str(ts)
        next_c = encode_cursor({"ts": ts_s, "fill_id": int(last["fill_id"])})
    return items, next_c


def portfolio_snapshot(
    conn: Connection,
    *,
    code: str,
    on_date: date,
    at: str | None = None,
) -> dict[str, Any] | None:
    """Ledger for ``on_date`` = YAML seed + fills ≤ as_of + T+2.

    ``at`` = HH:MM (HCM) → point-in-time slot; omit / 09:00 → opening; else EOD 15:00.
    Includes same-day trades, cash after trades, unsettled T+2. Not the static
    risk.portfolio row.
    """
    from decimal import Decimal
    from zoneinfo import ZoneInfo

    from undercurrent.execution.integrity import active_engine_config_hash
    from undercurrent.execution.pretrade import default_paths
    from undercurrent.risk.portfolio_ledger import load_provider_for_session, session_start

    port = conn.execute(
        text("SELECT portfolio_id, code, name FROM risk.portfolio WHERE code = :c"),
        {"c": code},
    ).mappings().first()
    if not port:
        return None
    pid = int(port["portfolio_id"])
    _, _, init_path = default_paths()
    eng_hash = active_engine_config_hash()
    hcm = ZoneInfo("Asia/Ho_Chi_Minh")
    opening = False
    if at and len(at) >= 4 and ":" in at:
        hh, mm = at.split(":")[:2]
        as_of = datetime(
            on_date.year, on_date.month, on_date.day, int(hh), int(mm), 0, tzinfo=hcm
        )
        opening = int(hh) < 9 or (int(hh) == 9 and int(mm) == 0)
        snapshot_label_vi = (
            f"Đầu phiên {on_date.isoformat()}"
            if opening
            else f"Tại mốc giờ {at}"
        )
        snapshot_label_en = (
            f"Session open {on_date.isoformat()}" if opening else f"At slot {at}"
        )
    else:
        # End of CONT session (HCM) so D's fills are included.
        as_of = datetime(on_date.year, on_date.month, on_date.day, 15, 0, 0, tzinfo=hcm)
        snapshot_label_vi = f"Cuối phiên {on_date.isoformat()}"
        snapshot_label_en = f"Session close {on_date.isoformat()}"
    if opening:
        as_of = session_start(on_date)
    provider = load_provider_for_session(
        conn,
        session_date=on_date,
        config_hash=eng_hash,
        init_path=init_path,
        portfolio_id=pid,
        as_of=as_of,
    )
    view = provider.get()
    assert view is not None
    holdings: list[dict[str, Any]] = []
    for pos in view.holdings:
        holdings.append(
            {
                "symbol": pos.symbol,
                "qty": int(pos.settled_qty + pos.unsettled_qty),
                "qty_settled": int(pos.settled_qty),
                "unsettled_qty": int(pos.unsettled_qty),
                "avg_px": None,
                "last_px": None,
                "mtm_vnd": None,
                "weight": None,
            }
        )
    # Mark-to-market at session close (last equity quote that day, else daily_bar close)
    for row in holdings:
        sym = str(row["symbol"])
        px_row = conn.execute(
            text(
                """
                SELECT COALESCE(
                         last_px,
                         CASE WHEN bid_px_1 IS NOT NULL AND ask_px_1 IS NOT NULL
                              THEN (bid_px_1 + ask_px_1) / 2 END,
                         ref_px
                       ) AS last_px
                FROM mkt.quote_snapshot
                WHERE session_date = :d AND symbol = :s
                  AND COALESCE(last_px, bid_px_1, ref_px) IS NOT NULL
                ORDER BY exchange_ts DESC LIMIT 1
                """
            ),
            {"d": on_date, "s": sym},
        ).mappings().first()
        if not px_row:
            px_row = conn.execute(
                text(
                    """
                    SELECT close_px AS last_px FROM ref.daily_bar
                    WHERE symbol = :s AND session_date <= :d
                    ORDER BY session_date DESC LIMIT 1
                    """
                ),
                {"d": on_date, "s": sym},
            ).mappings().first()
        if px_row and px_row.get("last_px") is not None:
            try:
                px = Decimal(str(px_row["last_px"]))
                row["last_px"] = str(px)
                row["mtm_vnd"] = str(px * Decimal(row["qty"]))
            except Exception:  # noqa: BLE001
                pass
    equity = sum(
        (Decimal(str(r["mtm_vnd"])) for r in holdings if r.get("mtm_vnd")),
        start=Decimal(0),
    )
    cash = Decimal(str(view.cash_vnd))
    nav = cash + equity
    for row in holdings:
        if row.get("mtm_vnd") and nav > 0:
            try:
                row["weight"] = float(Decimal(str(row["mtm_vnd"])) / nav)
            except Exception:  # noqa: BLE001
                row["weight"] = None
    buy_res = getattr(provider, "_buy_reserves", {}) or {}
    sell_res = getattr(provider, "_sell_reserves", {}) or {}
    buy_total = sum((Decimal(str(v)) for v in buy_res.values()), start=Decimal(0))
    reserves = {
        "buy_cash_vnd": str(buy_total),
        "sell_qty": {str(k): int(v) for k, v in sell_res.items()} if sell_res else {},
    }
    # T+2 settlement calendar from fills still unsettled as of EOD (view round-trip
    # drops _pending lots; rebuild from ledger fills).
    from undercurrent.market_rules.rules import settle_date as _settle_date

    settlement_calendar: list[dict[str, Any]] = []
    fill_cal = conn.execute(
        text(
            """
            SELECT o.symbol, o.side,
                   (f.ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS trade_date,
                   sum(f.qty)::bigint AS qty,
                   sum(f.px * f.qty)::numeric AS notional
            FROM exec.sim_fill f
            JOIN exec.sim_order o ON o.order_id = f.order_id
            WHERE o.portfolio_id = :p
              AND o.research_mode = FALSE
              AND f.config_hash = :h
              AND f.ts <= :as_of
              AND (f.ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date <= :d
            GROUP BY 1, 2, 3
            ORDER BY 3, 1
            """
        ),
        {"p": pid, "h": eng_hash, "d": on_date, "as_of": as_of},
    ).mappings().all()
    for fr in fill_cal:
        td = fr["trade_date"]
        if not hasattr(td, "isoformat"):
            continue
        settle_on = _settle_date(td)
        if settle_on <= on_date:
            continue  # already settled by opening of next sessions / EOD view
        settlement_calendar.append(
            {
                "symbol": fr["symbol"],
                "side": fr["side"],
                "qty": int(fr["qty"] or 0),
                "cash_proceeds": str(fr["notional"] or 0),
                "trade_date": td.isoformat(),
                "settle_on": settle_on.isoformat(),
            }
        )
    settlement_calendar.sort(key=lambda x: (x["settle_on"], x["symbol"]))
    # Same-day trades (fills) with ts ≤ as_of on on_date
    same_day = conn.execute(
        text(
            """
            SELECT f.fill_id, f.ts, o.order_id, o.symbol, o.side, f.px, f.qty, f.fee_vnd
            FROM exec.sim_fill f
            JOIN exec.sim_order o ON o.order_id = f.order_id
            WHERE o.portfolio_id = :p
              AND o.research_mode = FALSE
              AND f.config_hash = :h
              AND (f.ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date = :d
              AND f.ts <= :as_of
            ORDER BY f.ts, f.fill_id
            """
        ),
        {"p": pid, "h": eng_hash, "d": on_date, "as_of": as_of},
    ).mappings().all()
    same_day_trades = [
        {
            "fill_id": int(r["fill_id"]),
            "ts": r["ts"].isoformat() if hasattr(r["ts"], "isoformat") else str(r["ts"]),
            "order_id": int(r["order_id"]),
            "symbol": r["symbol"],
            "side": r["side"],
            "px": str(r["px"]),
            "qty": int(r["qty"]),
            "fee_vnd": str(r["fee_vnd"]),
        }
        for r in same_day
    ]
    # Last ledger change from a fill at or before the viewed clock; None = YAML seed only.
    last_fill = conn.execute(
        text(
            """
            SELECT max(f.ts)
            FROM exec.sim_fill f
            JOIN exec.sim_order o ON o.order_id = f.order_id
            WHERE o.portfolio_id = :p
              AND o.research_mode = FALSE
              AND f.config_hash = :h
              AND f.ts <= :as_of
            """
        ),
        {"p": pid, "h": eng_hash, "as_of": as_of},
    ).scalar()
    snap = conn.execute(
        text(
            """
            SELECT ts, nav, details
            FROM risk.portfolio_snapshot
            WHERE portfolio_id = :p AND ts::date <= :d
            ORDER BY ts DESC LIMIT 1
            """
        ),
        {"p": pid, "d": on_date},
    ).mappings().first()
    return {
        "code": port["code"],
        "name": port["name"],
        "cash_vnd": str(view.cash_vnd),
        "nav_vnd": str(nav),
        "equity_vnd": str(equity),
        "weight_warn": 0.20,
        "weight_reject": 0.30,
        "settled": {
            h["symbol"]: h["qty_settled"] for h in holdings if h["qty_settled"]
        },
        "unsettled": {
            h["symbol"]: h["unsettled_qty"] for h in holdings if h["unsettled_qty"]
        },
        "holdings": holdings,
        "positions": holdings,
        "settlement_calendar": settlement_calendar,
        "same_day_trades": same_day_trades,
        "last_fill_ts": last_fill.astimezone(hcm).isoformat() if last_fill else None,
        "snapshot_label": {"vi": snapshot_label_vi, "en": snapshot_label_en},
        "as_of": as_of.isoformat(),
        "snapshot": dict(snap) if snap else None,
        "date": on_date.isoformat(),
        "reserves": reserves,
    }
