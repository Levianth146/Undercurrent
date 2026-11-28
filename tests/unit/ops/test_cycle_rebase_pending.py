"""A pending SSI rebase keeps the cycle from reporting clean."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

from undercurrent.collector.ssi_rebase import save_pending
from undercurrent.cycle import runner


def test_pending_rebase_is_a_post_cycle_problem(tmp_path: Path) -> None:
    save_pending(tmp_path, {"AAA": {"factor": 0.98, "failure": "window failed"}})
    ok = {"input_fingerprint": "a", "status": "ok"}
    with (
        patch("undercurrent.cycle.runner.make_engine", return_value=MagicMock()),
        patch("undercurrent.cycle.runner.get_stage_run", return_value=ok),
    ):
        problems = runner.post_cycle_problems([date(2026, 11, 18)], bronze_root=tmp_path)
    assert problems == ["ssi_rebase_pending AAA: window failed"]
