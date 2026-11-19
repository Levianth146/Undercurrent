"""GET /v1/dq/{date}."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.store import queries as q

router = APIRouter(tags=["dq"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


@router.get("/dq/{session_date}")
def dq_day(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    report = q.dq_day_report(conn, session_date=session_date)
    if report is None:
        return wrap(
            {},
            data_as_of=datetime.now(_HCM),
            mode="REPLAY",
            source="NEO",
            quality="NO_DATA",
        )
    return wrap(
        report,
        data_as_of=datetime.now(_HCM),
        mode="REPLAY",
        source="NEO",
        quality="OK",
    )
