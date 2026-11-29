"""The batch list carries a label per UI language."""

from __future__ import annotations

import json
from pathlib import Path

from undercurrent.api.routers.batch_eval import _list_runs


def test_list_runs_label_per_language(tmp_path: Path) -> None:
    (tmp_path / "batch_accuracy-2026-11-16-seed42.json").write_text(json.dumps({"n": 50}))
    run = _list_runs(tmp_path)[0]
    assert run["label"] == "16/11 · 50 lệnh thử"
    assert run["label_en"] == "2026-11-16 · n=50"
