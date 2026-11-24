"""Session list quality must surface engine error as FAILED/DEGRADED, not NO_DATA."""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

from undercurrent.store.queries import list_session_summaries


def test_engine_error_session_quality_is_failed_with_reason() -> None:
    conn = MagicMock()
    conn.execute.return_value.fetchall.return_value = [(date(2026, 11, 18),)]
    conn.execute.return_value.mappings.return_value.all.return_value = []

    stages = {
        "ssi": {"status": "ok", "output_hashes": {}},
        "ingest": {"status": "ok", "output_hashes": {"frames": 1}},
        "engine": {
            "status": "error",
            "output_hashes": {"error": "marked_failed_after_crash"},
        },
    }

    def get_stage(_conn, *, session_date, stage):  # noqa: ANN001, ARG001
        return stages[stage]

    with patch("undercurrent.store.queries.get_stage_run", side_effect=get_stage):
        rows, _ = list_session_summaries(conn, limit=10)

    assert len(rows) == 1
    row = rows[0]
    assert row["session_date"] == "2026-11-18"
    assert row["engine"] == "error"
    assert row["quality"] == "FAILED"
    reason = str(row.get("quality_reason") or row.get("reason") or "")
    assert "marked_failed_after_crash" in reason
