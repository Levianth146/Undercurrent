"""ops.engine_state upserts for REPLAY/LIVE."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection


def upsert_engine_state(
    conn: Connection,
    *,
    run_id: str,
    mode: str,
    clock_ts: datetime | None,
    status: str,
    details: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO ops.engine_state (run_id, mode, clock_ts, heartbeat_at, status, details)
            VALUES (:run_id, :mode, :clock_ts, now(), :status, CAST(:details AS jsonb))
            ON CONFLICT (run_id) DO UPDATE SET
              clock_ts = EXCLUDED.clock_ts,
              heartbeat_at = now(),
              status = EXCLUDED.status,
              details = EXCLUDED.details
            """
        ),
        {
            "run_id": run_id,
            "mode": mode,
            "clock_ts": clock_ts,
            "status": status,
            "details": __import__("json").dumps(details or {}),
        },
    )


def live_running_for_date(conn: Connection, session_date: str) -> bool:
    row = conn.execute(
        text(
            """
            SELECT 1 FROM ops.engine_state
            WHERE mode = 'LIVE' AND status = 'RUNNING'
              AND details->>'session_date' = :d
            LIMIT 1
            """
        ),
        {"d": session_date},
    ).first()
    return row is not None
