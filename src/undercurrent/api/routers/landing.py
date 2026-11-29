"""GET /v1/landing — facts for the public landing page (read-only, nothing hard-coded)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.api.public_mode import HIDDEN_ROUTES, route_table
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.ops.lock_status import load_lock, lock_status_rows
from undercurrent.store import queries as q

router = APIRouter(tags=["landing"])


def _read_endpoints(request: Request) -> list[dict[str, str]]:
    hidden = HIDDEN_ROUTES if request.app.state.public is not None else frozenset()
    out = [
        {"method": method, "path": p}
        for method, p in route_table(request.app) - hidden
        if method == "GET"
    ]
    return sorted(out, key=lambda e: e["path"])


@router.get("/landing")
def landing_facts(
    request: Request,
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    from undercurrent.api.json_fmt import normalize_tree

    summaries, _ = q.list_session_summaries(conn, limit=500)
    complete = sorted((s for s in summaries if s["complete"]), key=lambda s: s["session_date"])
    last = complete[-1] if complete else None
    last_d = last["session_date"] if last else None

    instr = (
        conn.execute(
            text(
                """
            SELECT instrument_type, COUNT(*)::int AS n
            FROM ref.instrument
            WHERE in_universe
            GROUP BY instrument_type
            """
            )
        )
        .mappings()
        .all()
    )
    by_type = {str(r["instrument_type"]): int(r["n"]) for r in instr}

    eng_hash: str | None
    try:
        eng_hash = active_engine_config_hash()
    except Exception:  # noqa: BLE001
        eng_hash = None

    alerts = {"A": 0, "B": 0}
    if last_d and eng_hash:
        for r in conn.execute(
            text(
                """
                SELECT module, COUNT(*)::int AS n
                FROM analytics.alert
                WHERE session_date = :d AND config_hash = :h AND module IN ('A', 'B')
                GROUP BY module
                """
            ),
            {"d": last_d, "h": eng_hash},
        ).mappings():
            alerts[str(r["module"])] = int(r["n"])

    last_ingest_at = conn.execute(
        text(
            """
            SELECT MAX(finished_at) FROM ops.stage_run
            WHERE stage = 'ingest' AND status = 'ok'
            """
        )
    ).scalar()

    lock = load_lock()
    rows = lock_status_rows(conn, lock, engine_config_hash=eng_hash) if lock else []
    lock_counts = {
        k: sum(1 for r in rows if r["status"] == k) for k in ("match", "mismatch", "unknown")
    }

    payload = {
        "sessions": {
            "collected": len(complete),
            "first": complete[0]["session_date"] if complete else None,
            "last": last_d,
        },
        "symbols": {
            "equities": by_type.get("EQUITY", 0),
            "indices": by_type.get("INDEX", 0),
        },
        "alerts_last_session": {"session_date": last_d, **alerts},
        "last_ingest_at": last_ingest_at,
        "locks": {**lock_counts, "total": len(rows)},
        "engine_config_hash": eng_hash,
        "dq": {
            "session_date": last_d,
            "by_severity": ((last or {}).get("dq") or {}).get("by_severity") or {},
        },
        "endpoints": _read_endpoints(request),
    }
    return wrap(
        normalize_tree(payload),
        data_as_of=last_ingest_at,
        mode="REPLAY",
        source="NEO",
        quality="OK" if complete else "NO_DATA",
        engine_config_hash=eng_hash,
    )
