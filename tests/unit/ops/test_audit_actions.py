"""ops.audit_log writers for INGEST / PORTFOLIO_RESET / SIM_ORDER / CYCLE."""

from __future__ import annotations

from unittest.mock import MagicMock

from undercurrent.ops.audit import write_audit


def test_write_audit_binds_json_states() -> None:
    conn = MagicMock()
    write_audit(
        conn,
        action="CYCLE_RUN",
        entity="cycle",
        entity_id="2026-11-16..2026-11-18",
        before_state=None,
        after_state={"stages": [{"date": "2026-11-16", "stage": "engine", "decision": "CLEAN"}]},
    )
    assert conn.execute.called
    args, kwargs = conn.execute.call_args
    params = args[1] if len(args) > 1 else kwargs
    assert params["action"] == "CYCLE_RUN"
    assert params["eid"] == "2026-11-16..2026-11-18"
    assert "CLEAN" in (params["after"] or "")
    assert params["before"] is None
