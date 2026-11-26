"""GET /v1/pipeline — stage_run + lock match status (Ops workspace, read-only)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.ops.lock_status import load_lock, lock_status_rows

router = APIRouter(tags=["pipeline"])


@router.get("/pipeline")
def get_pipeline(
    conn: Annotated[Connection, Depends(db_conn)],
    limit: Annotated[int, Query(ge=1, le=200)] = 60,
) -> dict[str, Any]:
    from undercurrent.api.json_fmt import normalize_tree

    rows = conn.execute(
        text(
            """
            SELECT session_date, stage, input_fingerprint, output_hashes,
                   status, started_at, finished_at
            FROM ops.stage_run
            ORDER BY session_date DESC, stage ASC
            LIMIT :lim
            """
        ),
        {"lim": limit},
    ).mappings().all()
    items = [dict(r) for r in rows]
    last_ingest = conn.execute(
        text(
            """
            SELECT session_date, stage, status, finished_at, input_fingerprint
            FROM ops.stage_run
            WHERE stage = 'ingest' AND status = 'ok'
            ORDER BY finished_at DESC NULLS LAST, session_date DESC
            LIMIT 1
            """
        )
    ).mappings().first()
    eng_hash = None
    try:
        eng_hash = active_engine_config_hash()
    except Exception:  # noqa: BLE001
        eng_hash = None
    lock = load_lock()
    locks = lock_status_rows(conn, lock, engine_config_hash=eng_hash) if lock else []
    payload = {
        "stage_runs": items,
        "last_ingest": dict(last_ingest) if last_ingest else None,
        "engine_config_hash": eng_hash,
        "locks": locks,
    }
    data_as_of = last_ingest["finished_at"] if last_ingest else None
    return wrap(
        normalize_tree(payload),
        data_as_of=data_as_of,
        mode="REPLAY",
        source="NEO",
        quality="OK" if items else "NO_DATA",
        engine_config_hash=eng_hash,
    )
