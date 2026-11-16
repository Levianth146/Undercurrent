"""F004 report display helpers — S± by class, 2 dp."""

from __future__ import annotations

from undercurrent.analytics.foreign_report import _round2, _s_display


def test_s_display_distribution_uses_s_neg() -> None:
    label, val = _s_display({"class": "STEALTH_DISTRIBUTION", "s_pos": 1.23, "s_neg": 9.876})
    assert label == "S−"
    assert val == 9.88


def test_s_display_accumulation_uses_s_pos() -> None:
    label, val = _s_display({"class": "AGGRESSIVE_ACCUMULATION", "s_pos": 4.444, "s_neg": 0.1})
    assert label == "S+"
    assert val == 4.44


def test_s_display_neutral_uses_max() -> None:
    label, val = _s_display({"class": None, "s_pos": 2.0, "s_neg": 5.0})
    assert label == "S"
    assert val == 5.0


def test_round2() -> None:
    assert _round2(1.2345) == 1.23
    assert _round2(None) is None
