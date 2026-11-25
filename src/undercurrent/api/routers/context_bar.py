"""GET /v1/context — global context bar (session, market calendar, hash, freshness)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.market_rules import is_trading_day, session_phase_at

router = APIRouter(tags=["context"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _market_status(session_date: date, *, now: datetime) -> dict[str, Any]:
    trading = is_trading_day(session_date)
    today = now.astimezone(_HCM).date()
    if not trading:
        # Weekday but not trading → holiday in market_rules calendar
        kind = "HOLIDAY" if session_date.weekday() < 5 else "WEEKEND"
        return {
            "code": kind,
            "is_trading_day": False,
            "phase": None,
            "label_vi": "Nghỉ lễ" if kind == "HOLIDAY" else "Cuối tuần",
            "label_en": "Holiday" if kind == "HOLIDAY" else "Weekend",
        }
    if session_date != today:
        return {
            "code": "CLOSED",
            "is_trading_day": True,
            "phase": None,
            "label_vi": "Phiên đã đóng",
            "label_en": "Session closed",
        }
    phase = session_phase_at("HOSE", now) or "CLOSED"
    labels = {
        "ATO": ("ATO", "ATO"),
        "CONT": ("Liên tục", "Continuous"),
        "ATC": ("ATC", "ATC"),
        "BREAK": ("Nghỉ giữa phiên", "Break"),
        "CLOSED": ("Đóng cửa", "Closed"),
    }
    vi, en = labels.get(str(phase).upper(), (str(phase), str(phase)))
    return {
        "code": str(phase).upper(),
        "is_trading_day": True,
        "phase": str(phase).upper(),
        "label_vi": vi,
        "label_en": en,
    }


@router.get("/context")
def get_context(
    conn: Annotated[Connection, Depends(db_conn)],
    session_date: Annotated[date | None, Query()] = None,
) -> dict[str, Any]:
    from undercurrent.api.json_fmt import normalize_tree

    now = datetime.now(_HCM)
    d = session_date or now.date()
    market = _market_status(d, now=now)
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
        "market": market,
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
