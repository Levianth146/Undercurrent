"""FORMULAS §A7 — room utilization."""

from __future__ import annotations

from undercurrent.analytics.foreign_flow import room_tight, room_utilization


def test_ru_basic() -> None:
    assert room_utilization(5.0, 100.0) == 0.95
    assert room_utilization(None, 100.0) is None
    assert room_utilization(5.0, None) is None
    assert room_utilization(5.0, 0.0) is None


def test_room_tight() -> None:
    assert room_tight(0.95, threshold=0.95) is True
    assert room_tight(0.94, threshold=0.95) is False
    assert room_tight(None, threshold=0.95) is False
