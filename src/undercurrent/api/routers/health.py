"""GET /v1/health."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.store import queries as q

router = APIRouter(tags=["health"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


@router.get("/health")
def get_health(conn: Annotated[Connection, Depends(db_conn)]) -> dict[str, Any]:
    ok = q.db_ping(conn)
    latest = q.latest_complete_session_date(conn) if ok else None
    quality = "OK" if ok and latest else ("DEGRADED" if not ok else "NO_DATA")
    return wrap(
        {
            "db_ok": ok,
            "latest_complete_session_date": latest.isoformat() if latest else None,
        },
        data_as_of=datetime.now(_HCM),
        mode="REPLAY",
        source="NEO",
        quality=quality,  # type: ignore[arg-type]
    )
