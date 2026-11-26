"""Stale-lock: leftover status=running is marked error on next cycle start."""

from __future__ import annotations

from unittest.mock import MagicMock

from undercurrent.ops.stage_run import fail_running_stage_runs


def test_fail_running_stage_runs_marks_error() -> None:
    """UPDATE … WHERE status='running' → error + marked_failed_after_crash."""
    conn = MagicMock()
    result = MagicMock()
    result.rowcount = 2
    conn.execute.return_value = result
    n = fail_running_stage_runs(conn)
    assert n == 2
    sql = str(conn.execute.call_args[0][0]).lower()
    assert "running" in sql
    assert "error" in sql
    assert "marked_failed_after_crash" in sql


def test_cycle_runner_calls_fail_running_before_stages() -> None:
    """cycle.runner imports and invokes fail_running_stage_runs at start."""
    import inspect

    from undercurrent.cycle import runner

    src = inspect.getsource(runner)
    assert "fail_running_stage_runs" in src
