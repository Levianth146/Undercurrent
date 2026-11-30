"""Foreign flow GETs."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Query
from sqlalchemy.engine import Connection

from undercurrent.api.deps import DuplicateRunsError, db_conn, raise_duplicate_http, resolve_run
from undercurrent.api.envelope import wrap
from undercurrent.api.json_fmt import normalize_tree
from undercurrent.api.params import BarCursor, Slot
from undercurrent.store import queries as q

router = APIRouter(tags=["foreign"])


@router.get("/foreign/{session_date}")
def foreign_ranking(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
    at: Slot | None = None,
    config_hash: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> dict[str, Any]:
    try:
        resolved = resolve_run(conn, session_date=session_date, engine_config_hash=config_hash)
    except DuplicateRunsError as exc:
        raise_duplicate_http(exc)
        raise
    if resolved.quality == "NO_DATA" or not resolved.run_id:
        from undercurrent.api.quick_read import foreign_quick_read

        return wrap(
            {
                "ranking": [],
                "quick_read": foreign_quick_read([], quality="NO_DATA"),
            },
            data_as_of=None,
            mode=resolved.mode,
            source="NEO",
            quality="NO_DATA",
            engine_config_hash=resolved.engine_config_hash,
            stage_hint=resolved.stage_hint,
        )
    rows, as_of = q.foreign_ranking(
        conn,
        session_date=session_date,
        config_hash=resolved.engine_config_hash,
        at_minute=at,
        limit=limit,
    )
    from undercurrent.api.insight.direction import enrich_ranking_alert_explains
    from undercurrent.api.quick_read import foreign_quick_read

    rows = enrich_ranking_alert_explains(list(rows))
    # open_alerts.ts → +07 strings; wrap list as object so quick_read can attach
    qr = foreign_quick_read(
        cast(list[Mapping[str, Any]], rows),
        quality=resolved.quality,
        dq_flags=resolved.dq_flags,
    )
    data = normalize_tree({"ranking": rows, "quick_read": qr})
    return wrap(
        data,
        data_as_of=as_of,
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
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
    cursor: BarCursor | None = None,
) -> dict[str, Any]:
    """1-minute foreign series for a symbol (full continuous session)."""
    try:
        resolved = resolve_run(conn, session_date=session_date, engine_config_hash=config_hash)
    except DuplicateRunsError as exc:
        raise_duplicate_http(exc)
        raise
    if resolved.quality == "NO_DATA" or not resolved.engine_config_hash:
        return wrap(
            {"points": []},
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
    data = normalize_tree({"points": rows})
    last_ts = rows[-1]["ts"] if rows else None
    return wrap(
        data,
        data_as_of=last_ts if last_ts is not None else None,
        mode=resolved.mode,
        source="NEO",
        quality=resolved.quality if rows else "NO_DATA",
        run_id=resolved.run_id,
        engine_config_hash=resolved.engine_config_hash,
        stage_hint=resolved.stage_hint,
        next_cursor=next_c,
        dq_flags=resolved.dq_flags if rows else None,
    )
