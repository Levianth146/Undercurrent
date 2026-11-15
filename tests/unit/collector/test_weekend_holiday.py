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


def test_ssi_observed_hose_holidays_2026_closed() -> None:
    """2026 HOSE non-trading days verified against SSI daily history."""
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    closed = [
        datetime(2026, 1, 2, 10, 0, tzinfo=HCM),
        datetime(2026, 2, 16, 10, 0, tzinfo=HCM),
        datetime(2026, 2, 20, 10, 0, tzinfo=HCM),
        datetime(2026, 4, 27, 10, 0, tzinfo=HCM),
        datetime(2026, 4, 30, 10, 0, tzinfo=HCM),
        datetime(2026, 5, 1, 10, 0, tzinfo=HCM),
        datetime(2026, 8, 31, 10, 0, tzinfo=HCM),
        datetime(2026, 9, 1, 10, 0, tzinfo=HCM),
        datetime(2026, 9, 2, 10, 0, tzinfo=HCM),
    ]
    for ts in closed:
        assert book.is_trading_day(ts) is False
        assert book.phase_at("HOSE", ts) is None


def test_weekday_cont_still_works() -> None:
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    ts = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)  # Tuesday
    assert book.phase_at("HOSE", ts) == "CONT_AM"
