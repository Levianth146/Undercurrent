"""skipped/dirty engine must be PENDING_RERUN, never DEGRADED."""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

from undercurrent.store.queries import list_session_summaries


def test_engine_skipped_is_pending_rerun_with_reason() -> None:
    conn = MagicMock()
    conn.execute.return_value.fetchall.return_value = [(date(2026, 11, 19),)]
    conn.execute.return_value.mappings.return_value.all.return_value = []

    stages = {
        "ssi": {"status": "ok", "output_hashes": {}, "input_fingerprint": "ssi-ok"},
        "ingest": {"status": "ok", "output_hashes": {"frames": 1}, "input_fingerprint": "ing-ok"},
        "engine": {
            "status": "skipped",
            "output_hashes": {"bars_hash": "x"},
            "input_fingerprint": "DIRTY:old-fp",
        },
    }

    def get_stage(_conn, *, session_date, stage):  # noqa: ANN001, ARG001
        return stages[stage]

    with patch("undercurrent.store.queries.get_stage_run", side_effect=get_stage):
        rows, _ = list_session_summaries(conn, limit=10)

    assert len(rows) == 1
    row = rows[0]
    assert row["session_date"] == "2026-11-19"
    assert row["engine"] == "skipped"
    assert row["quality"] == "PENDING_RERUN"
    assert row["quality"] != "DEGRADED"
    reason = str(row.get("quality_reason") or "")
    assert "engine=skipped" in reason or "DIRTY" in reason


def test_complete_session_with_dq_errors_is_degraded() -> None:
    conn = MagicMock()
    conn.execute.return_value.fetchall.return_value = [(date(2026, 11, 18),)]

    # First mappings().all() is _dq_rollup; return ERROR count.
    dq_rows = [{"severity": "ERROR", "n": 2}]
    conn.execute.return_value.mappings.return_value.all.return_value = dq_rows

    stages = {
        "ssi": {"status": "ok", "output_hashes": {}, "input_fingerprint": "a"},
        "ingest": {"status": "ok", "output_hashes": {}, "input_fingerprint": "b"},
        "engine": {"status": "ok", "output_hashes": {}, "input_fingerprint": "c"},
    }

    def get_stage(_conn, *, session_date, stage):  # noqa: ANN001, ARG001
        return stages[stage]

    with patch("undercurrent.store.queries.get_stage_run", side_effect=get_stage):
        rows, _ = list_session_summaries(conn, limit=10)

    assert rows[0]["quality"] == "DEGRADED"
    assert "dq errors" in str(rows[0].get("quality_reason") or "")
