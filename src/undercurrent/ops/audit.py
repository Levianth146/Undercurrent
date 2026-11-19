"""ops.audit_log writers for cycle / ingest / portfolio / sim submit."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.engine import Connection
from sqlalchemy.sql import text


def write_audit(
    conn: Connection,
    *,
    action: str,
    entity: str | None = None,
    entity_id: str | None = None,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
    actor: str = "SYSTEM",
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO ops.audit_log (
              actor, action, entity, entity_id, before_state, after_state
            )
            VALUES (
              :actor, :action, :entity, :eid,
              CAST(:before AS jsonb), CAST(:after AS jsonb)
            )
            """
        ),
        {
            "actor": actor,
            "action": action,
            "entity": entity,
            "eid": entity_id,
            "before": json.dumps(before_state) if before_state is not None else None,
            "after": json.dumps(after_state) if after_state is not None else None,
        },
    )
