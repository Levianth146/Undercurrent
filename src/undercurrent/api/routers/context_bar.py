"""GET /v1/context — global context bar (today's market, slot phase, hash, freshness)."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.api.params import Slot
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.market_rules import is_trading_day, session_phase_at
from undercurrent.market_rules.rules import is_continuous_phase

router = APIRouter(tags=["context"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _phase_code(ts: datetime) -> str | None:
    """HOSE clock phase with CONT_AM/CONT_PM folded into CONT; None on non-trading days."""
    if not is_trading_day(ts.date()):
        return None
    phase = session_phase_at("HOSE", ts)
    if phase is None:
        return None
    return "CONT" if is_continuous_phase(phase) else str(phase).upper()


def _today_status(now: datetime) -> dict[str, Any]:
    """Wall-clock market status for today — independent of the selected session."""
    today = now.date()
    if not is_trading_day(today):
        code = "HOLIDAY" if today.weekday() < 5 else "WEEKEND"
    else:
        phase = _phase_code(now)
        code = "BREAK" if phase == "BREAK" else "CLOSED" if phase in (None, "CLOSED") else "OPEN"
    return {"date": today.isoformat(), "code": code}


def _slot_phase(d: date, at: str | None) -> dict[str, Any]:
    if not at:
        return {"at": None, "code": None}
    try:
        hh, mm = (int(x) for x in at.split(":")[:2])
        ts = datetime.combine(d, time(hh, mm), tzinfo=_HCM)
    except ValueError:
        return {"at": at, "code": None}
    return {"at": f"{hh:02d}:{mm:02d}", "code": _phase_code(ts)}


@router.get("/context")
def get_context(
    conn: Annotated[Connection, Depends(db_conn)],
    session_date: Annotated[date | None, Query()] = None,
    at: Annotated[Slot | None, Query(description="Slot HH:MM Asia/Ho_Chi_Minh")] = None,
) -> dict[str, Any]:
    from undercurrent.api.json_fmt import normalize_tree

    now = datetime.now(_HCM)
    d = session_date or now.date()
    eng_hash = None
    try:
        eng_hash = active_engine_config_hash()
    except Exception:  # noqa: BLE001
        eng_hash = None
    # Freshness = last ingested session/stage_run — not live EC2 collector health
    last_ingest = conn.execute(
        text(
            """
            SELECT session_date, stage, status, finished_at
            FROM ops.stage_run
            WHERE stage = 'ingest' AND status = 'ok'
            ORDER BY finished_at DESC NULLS LAST, session_date DESC
            LIMIT 1
            """
        )
    ).mappings().first()
    last_engine = conn.execute(
        text(
            """
            SELECT session_date, stage, status, finished_at
            FROM ops.stage_run
            WHERE stage = 'engine' AND status = 'ok'
            ORDER BY finished_at DESC NULLS LAST, session_date DESC
            LIMIT 1
            """
        )
    ).mappings().first()
    payload = {
        "session_date": d.isoformat(),
        "today": _today_status(now),
        "slot_phase": _slot_phase(d, at),
        "engine_config_hash": eng_hash,
        "freshness": {
            "last_ingest_session": (
                last_ingest["session_date"].isoformat() if last_ingest else None
            ),
            "last_ingest_at": last_ingest["finished_at"] if last_ingest else None,
            "last_engine_session": (
                last_engine["session_date"].isoformat() if last_engine else None
            ),
            "last_engine_at": last_engine["finished_at"] if last_engine else None,
            "source": "stage_run",
        },
    }
    return wrap(
        normalize_tree(payload),
        data_as_of=last_ingest["finished_at"] if last_ingest else None,
        mode="REPLAY",
        source="NEO",
        quality="OK",
        engine_config_hash=eng_hash,
    )
