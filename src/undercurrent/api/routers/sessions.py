"""GET /v1/sessions."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.api.params import SessionCursor
from undercurrent.store import queries as q

router = APIRouter(tags=["sessions"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


@router.get("/sessions")
def list_sessions(
    conn: Annotated[Connection, Depends(db_conn)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    cursor: SessionCursor | None = None,
) -> dict[str, Any]:
    rows, next_c = q.list_session_summaries(conn, limit=limit, cursor=cursor)
    quality = "OK" if rows else "NO_DATA"
    return wrap(
        rows,
        data_as_of=datetime.now(_HCM),
        mode="REPLAY",
        source="NEO",
        quality=quality,  # type: ignore[arg-type]
        next_cursor=next_c,
    )
