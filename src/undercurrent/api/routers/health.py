"""GET /v1/health — provenance metrics (no fake socket connected)."""

from __future__ import annotations

from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.store import queries as q

router = APIRouter(tags=["health"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _neo_block(conn: Connection, session_date: Any) -> dict[str, Any]:
    if session_date is None:
        return {
            "last_frame_ts": None,
            "frames_today": None,
            "disconnects_during_cont": None,
            "feed_gap_bars": None,
            "token_renewals_today": None,
        }
    # Prefer PIPELINE_STATS (indexed ops.dq_issue) over COUNT(*) on quote_snapshot
    # which is multi-million rows and dominated status-bar RTT.
    import json

    stats_row = conn.execute(
        text(
            """
            SELECT details FROM ops.dq_issue
            WHERE session_date = :d AND issue_type = 'PIPELINE_STATS'
            ORDER BY detected_at DESC NULLS LAST, issue_id DESC
            LIMIT 1
            """
        ),
        {"d": session_date},
    ).mappings().first()
    frames: int = 0
    last_ts = None
    if stats_row and stats_row.get("details") is not None:
        details = stats_row["details"]
        if isinstance(details, str):
            try:
                details = json.loads(details)
            except json.JSONDecodeError:
                details = {}
        if isinstance(details, dict):
            frames = int(details.get("frames_seen") or details.get("frames") or 0)
    last_ts = conn.execute(
        text(
            """
            SELECT MAX(exchange_ts) FROM mkt.quote_snapshot
            WHERE session_date = :d
            """
        ),
        {"d": session_date},
    ).scalar()
    if frames <= 0:
        # Fallback only when PIPELINE_STATS missing — avoid on the hot path
        frames_raw = conn.execute(
            text(
                """
                SELECT COUNT(*)::int FROM mkt.quote_snapshot
                WHERE session_date = :d
                """
            ),
            {"d": session_date},
        ).scalar()
        frames = int(frames_raw or 0)
    disconnects = conn.execute(
        text(
            """
            SELECT COUNT(*)::int FROM ops.conn_event
            WHERE ts::date = :d AND event ILIKE '%disconnect%'
            """
        ),
        {"d": session_date},
    ).scalar()
    feed_gaps = conn.execute(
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
    if not renewals:
        renewals = conn.execute(
            text(
                """
                SELECT COUNT(*)::int FROM ops.conn_event
                WHERE ts::date = :d AND event ILIKE '%token%'
                """
            ),
            {"d": session_date},
        ).scalar()
    return {
        "last_frame_ts": last_ts.astimezone(_HCM).isoformat() if last_ts else None,
        "frames_today": int(frames or 0),
        "disconnects_during_cont": int(disconnects or 0),
        "feed_gap_bars": int(feed_gaps or 0),
        "token_renewals_today": int(renewals or 0),
    }


def _ssi_block(conn: Connection) -> dict[str, Any]:
    last = conn.execute(text("SELECT MAX(session_date) FROM ref.daily_bar")).scalar()
    missing = None
    try:
        missing = conn.execute(
            text(
                """
                SELECT COUNT(*)::int FROM ref.trading_calendar c
                WHERE c.is_trading_day IS TRUE
                  AND c.session_date <= CURRENT_DATE
                  AND NOT EXISTS (
                    SELECT 1 FROM ref.daily_bar b WHERE b.session_date = c.session_date
                  )
                """
            )
        ).scalar()
    except Exception:
        missing = None
    return {
        "last_daily_bar_date": last.isoformat() if last else None,
        "missing_vs_calendar": int(missing) if missing is not None else None,
    }


@router.get("/health")
def get_health(conn: Annotated[Connection, Depends(db_conn)]) -> dict[str, Any]:
    ok = q.db_ping(conn)
    latest = q.latest_complete_session_date(conn) if ok else None
    dq = q.dq_day_report(conn, session_date=latest) if ok and latest else None
    flags: list[str] = []
    if dq and dq.get("issues"):
        flags = sorted({str(i.get("issue_type")) for i in dq["issues"] if i.get("issue_type")})
    dq_status = "DEGRADED" if flags else ("OK" if ok and latest else "DEGRADED")
    if not ok:
        dq_status = "DEGRADED"
    quality = "OK" if ok and latest else ("DEGRADED" if not ok else "NO_DATA")
    eng_hash = None
    try:
        eng_hash = active_engine_config_hash()
    except Exception:
        eng_hash = None
    neo = _neo_block(conn, latest) if ok else _neo_block(conn, None)
    ssi = _ssi_block(conn) if ok else {
        "last_daily_bar_date": None,
        "missing_vs_calendar": None,
    }
    # data_as_of = last market data time, never wall clock
    data_as_of = None
    if neo.get("last_frame_ts"):
        data_as_of = neo["last_frame_ts"]
    return wrap(
        {
            "db_ok": ok,
            "latest_complete_session": latest.isoformat() if latest else None,
            "latest_complete_session_date": latest.isoformat() if latest else None,
            "engine_config_hash": eng_hash,
            "dq_status": dq_status,
            "dq_flags": flags,
            "neo": neo,
            "ssi": ssi,
        },
        data_as_of=data_as_of,
        mode="REPLAY",
        source="NEO",
        quality=quality,  # type: ignore[arg-type]
        engine_config_hash=eng_hash,
        dq_flags=flags or None,
    )
