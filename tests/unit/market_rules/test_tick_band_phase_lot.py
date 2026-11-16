"""Unit tests for market_rules — hand-checked against configs/market_rules.yaml."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from undercurrent.market_rules import (
    exchange_for_symbol,
    lot_size,
    price_band_for_symbol,
    price_band_pct,
    round_lot,
    round_to_tick,
    session_phase_at,
    tick_size,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_hose_tick_ladder() -> None:
    # price < 10_000 → tick 10; 10k–50k → 50; else 100
    assert tick_size("HOSE", 9999) == Decimal("10")
    assert tick_size("HOSE", 10000) == Decimal("50")
    assert tick_size("HOSE", 49999) == Decimal("50")
    assert tick_size("HOSE", 50000) == Decimal("100")


def test_hnx_upcom_tick() -> None:
    assert tick_size("HNX", 12345) == Decimal("100")
    assert tick_size("UPCOM", 12345) == Decimal("100")


def test_futures_tick() -> None:
    assert tick_size("FUTURE", 1859.5999755859375) == Decimal("0.1")
    assert round_to_tick("FUTURE", 1859.5999755859375) == Decimal("1859.6")


def test_round_to_tick_hose() -> None:
    assert round_to_tick("HOSE", 21147) == Decimal("21150")  # tick 50


def test_price_bands() -> None:
    assert price_band_pct("HOSE") == Decimal("0.07")
    assert price_band_pct("HNX") == Decimal("0.10")
    assert price_band_pct("UPCOM") == Decimal("0.15")
    assert price_band_pct("FUTURE") == Decimal("0.07")


def test_exchange_history_mch() -> None:
    # until 2025-12-17 inclusive → UPCOM
    assert exchange_for_symbol("MCH", date(2025, 12, 17), current_exchange="HOSE") == "UPCOM"
    assert exchange_for_symbol("MCH", date(2025, 12, 18), current_exchange="HOSE") == "HOSE"
    assert price_band_for_symbol("MCH", date(2025, 12, 1), current_exchange="HOSE") == Decimal(
        "0.15"
    )


def test_lot_rounding() -> None:
    assert lot_size() == 100
    assert round_lot(250) == 200
    assert round_lot(99) == 0


def test_session_phase_hose_ato() -> None:
    ts = datetime(2026, 11, 16, 9, 10, tzinfo=HCM)
    assert session_phase_at("HOSE", ts) == "ATO"


def test_session_phase_hose_cont_and_break() -> None:
    assert session_phase_at("HOSE", datetime(2026, 11, 16, 10, 0, tzinfo=HCM)) == "CONT_AM"
    assert session_phase_at("HOSE", datetime(2026, 11, 16, 12, 0, tzinfo=HCM)) == "BREAK"


def test_session_phase_holiday() -> None:
    # 2026-01-01 in holidays
    assert session_phase_at("HOSE", datetime(2026, 1, 1, 10, 0, tzinfo=HCM)) is None


def test_futures_market_alias_fu() -> None:
    assert session_phase_at("FU", datetime(2026, 11, 16, 8, 50, tzinfo=HCM)) == "ATO"


def test_unknown_exchange_tick() -> None:
    with pytest.raises(KeyError):
        tick_size("NOPE", 100)
