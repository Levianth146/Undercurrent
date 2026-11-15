"""Coverage windows arm only in CONT phases (fake clock)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from undercurrent.collector.coverage import CoverageTracker
from undercurrent.collector.session_phase import SessionPhaseBook, is_continuous

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_cont_am_is_continuous() -> None:
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    ts = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    assert is_continuous(book.phase_at("HOSE", ts))
    assert book.should_arm_coverage(ts) is True


def test_ato_does_not_arm() -> None:
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    ts = datetime(2026, 11, 17, 9, 5, tzinfo=HCM)
    assert book.should_arm_coverage(ts) is False


def test_break_does_not_arm() -> None:
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    ts = datetime(2026, 11, 17, 12, 0, tzinfo=HCM)
    assert book.should_arm_coverage(ts) is False


def test_cont_pm_rearms_after_lunch() -> None:
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    am = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    pm = datetime(2026, 11, 17, 13, 5, tzinfo=HCM)
    assert book.coverage_slot(am) == "CONT_AM"
    assert book.coverage_slot(pm) == "CONT_PM"
    assert book.coverage_slot(am) != book.coverage_slot(pm)


def test_market_session_lo_arms() -> None:
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    assert book.arm_from_market_status("LO") is True
    assert book.arm_from_market_status("ATO") is False
    assert book.arm_from_market_status("ATC") is False


def test_coverage_respects_cont_flag_with_fake_clock() -> None:
    tr = CoverageTracker(window_sec=60)
    tr.expected_equity_keys = {"HPG"}
    now = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    tr.reset_window(now)
    # outside cont → missing ignored
    later = datetime(2026, 11, 17, 10, 2, tzinfo=HCM)
    assert tr.missing_equities(later, cont=False) == []
    assert tr.missing_equities(later, cont=True) == ["HPG"]
