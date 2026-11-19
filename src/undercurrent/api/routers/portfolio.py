"""GET /v1/portfolio/{code}."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.store import queries as q

router = APIRouter(tags=["portfolio"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


@router.get("/portfolio/{code}")
def get_portfolio(
    code: str,
    conn: Annotated[Connection, Depends(db_conn)],
    date_: Annotated[date, Query(alias="date")],
) -> dict[str, Any]:
    snap = q.portfolio_snapshot(conn, code=code, on_date=date_)
    if snap is None:
        raise HTTPException(status_code=404, detail="Unknown portfolio code")
    return wrap(
        snap,
        data_as_of=datetime.now(_HCM),
        mode="REPLAY",
        source="NEO",
        quality="OK",
    )
