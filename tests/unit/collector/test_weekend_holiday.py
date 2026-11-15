"""phase_at is None on weekends and configured holidays."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from undercurrent.collector.session_phase import SessionPhaseBook

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_saturday_none() -> None:
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    # 2026-11-14 is Saturday
    ts = datetime(2026, 11, 14, 10, 0, tzinfo=HCM)
    assert book.phase_at("HOSE", ts) is None


def test_sunday_none() -> None:
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    ts = datetime(2026, 11, 15, 10, 0, tzinfo=HCM)
    assert book.phase_at("HOSE", ts) is None


def test_holiday_none() -> None:
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    # holiday listed in market_rules.yaml
    ts = datetime(2026, 1, 1, 10, 0, tzinfo=HCM)
    assert book.phase_at("HOSE", ts) is None


def test_weekday_cont_still_works() -> None:
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    ts = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)  # Tuesday
    assert book.phase_at("HOSE", ts) == "CONT_AM"
