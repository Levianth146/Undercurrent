from __future__ import annotations

from undercurrent.dq.report import _percentile


def test_percentile_basic() -> None:
    assert _percentile([1.0, 2.0, 3.0, 4.0], 0.5) == 2.5
    assert _percentile([], 0.5) is None
