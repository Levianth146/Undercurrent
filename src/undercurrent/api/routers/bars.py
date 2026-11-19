"""1m bars GET."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.engine import Connection

from undercurrent.api.deps import DuplicateRunsError, db_conn, raise_duplicate_http, resolve_run
from undercurrent.api.envelope import wrap
from undercurrent.api.json_fmt import normalize_tree
from undercurrent.store import queries as q

router = APIRouter(tags=["bars"])


@router.get("/bars/{session_date}/{symbol}")
def get_bars(
    session_date: date,
    symbol: str,
    conn: Annotated[Connection, Depends(db_conn)],
    config_hash: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    cursor: str | None = None,
) -> dict[str, Any]:
    try:
        resolved = resolve_run(conn, session_date=session_date, engine_config_hash=config_hash)
    except DuplicateRunsError as exc:
        raise_duplicate_http(exc)
        raise
    if resolved.quality == "NO_DATA":
        return wrap(
            [],
            data_as_of=None,
            mode=resolved.mode,
            source="NEO",
            quality="NO_DATA",
            engine_config_hash=resolved.engine_config_hash,
            stage_hint=resolved.stage_hint,
        )
    rows, next_c = q.bars_1m(
        conn,
        session_date=session_date,
        config_hash=resolved.engine_config_hash,
        symbol=symbol,
        limit=limit,
        cursor=cursor,
    )
    data = normalize_tree(rows)
    last = rows[-1]["bar_end"] if rows else None
    return wrap(
        data,
        data_as_of=last,
        mode=resolved.mode,
        source="NEO",
        quality=resolved.quality if data else "NO_DATA",
        run_id=resolved.run_id,
        engine_config_hash=resolved.engine_config_hash,
        stage_hint=resolved.stage_hint,
        next_cursor=next_c,
        dq_flags=resolved.dq_flags if data else None,
    )
