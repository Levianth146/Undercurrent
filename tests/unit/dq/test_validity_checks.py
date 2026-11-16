"""Additional DQ validity helpers — band / off-tick / lunch non-stale placeholders."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.market_rules import price_band_for_symbol, round_to_tick, session_phase_at

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_off_tick_detectable_via_round() -> None:
    px = Decimal("21147")
    assert round_to_tick("HOSE", px) != px


def test_band_uses_history() -> None:
    assert price_band_for_symbol("MCH", date(2025, 12, 1), current_exchange="HOSE") == Decimal(
        "0.15"
    )


def test_lunch_is_break_not_cont() -> None:
    assert session_phase_at("HOSE", datetime(2026, 11, 16, 12, 0, tzinfo=HCM)) == "BREAK"
