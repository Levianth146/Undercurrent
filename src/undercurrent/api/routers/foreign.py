"""Foreign flow GETs."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.engine import Connection

from undercurrent.api.deps import DuplicateRunsError, db_conn, raise_duplicate_http, resolve_run
from undercurrent.api.envelope import wrap
from undercurrent.store import queries as q

router = APIRouter(tags=["foreign"])


@router.get("/foreign/{session_date}")
def foreign_ranking(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
    at: Annotated[str | None, Query(pattern=r"^[0-2][0-9]:[0-5][0-9]$")] = None,
    config_hash: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> dict[str, Any]:
    try:
        resolved = resolve_run(conn, session_date=session_date, engine_config_hash=config_hash)
    except DuplicateRunsError as exc:
        raise_duplicate_http(exc)
        raise
    if resolved.quality == "NO_DATA" or not resolved.run_id:
        return wrap(
            [],
            data_as_of=None,
            mode=resolved.mode,
            source="NEO",
            quality="NO_DATA",
            engine_config_hash=resolved.engine_config_hash,
            stage_hint=resolved.stage_hint,
        )
    rows = q.foreign_ranking(
        conn,
        session_date=session_date,
        config_hash=resolved.engine_config_hash,
        at_minute=at,
        limit=limit,
    )
    return wrap(
        rows,
        data_as_of=None,
        mode=resolved.mode,
        source="NEO",
        quality=resolved.quality if rows else "NO_DATA",
        run_id=resolved.run_id,
        engine_config_hash=resolved.engine_config_hash,
        stage_hint=resolved.stage_hint,
        dq_flags=resolved.dq_flags if rows else None,
    )


@router.get("/foreign/{session_date}/{symbol}")
def foreign_series(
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
    rows, next_c = q.foreign_series(
        conn,
        session_date=session_date,
        config_hash=resolved.engine_config_hash,
        symbol=symbol,
        limit=limit,
        cursor=cursor,
    )
    return wrap(
        rows,
        data_as_of=None,
        mode=resolved.mode,
        source="NEO",
        quality=resolved.quality if rows else "NO_DATA",
        run_id=resolved.run_id,
        engine_config_hash=resolved.engine_config_hash,
        stage_hint=resolved.stage_hint,
        next_cursor=next_c,
        dq_flags=resolved.dq_flags if rows else None,
    )
