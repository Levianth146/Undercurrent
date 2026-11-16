"""Daily ADV/σ readers — shape-level unit without DB when no rows."""

from __future__ import annotations

from undercurrent.bars import baseline as bl


def test_module_exports() -> None:
    assert callable(bl.adv20_vnd)
    assert callable(bl.sigma_d)
