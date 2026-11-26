"""Unit tests for portfolio daily P&L (r19a7)."""

from __future__ import annotations

from decimal import Decimal

from undercurrent.risk.daily_pnl import daily_symbol_pnl


def test_buy_day_mtm_not_counted_as_pnl() -> None:
    """Buying 41_400 shares at ~241.5k must not show ~+10 tỷ as P&L."""
    # Start: 50_300 sh @ 240k = 12.072 tỷ; end: 91_700 @ 241.5k ≈ 22.145 tỷ
    # Buy notional ≈ 10.01 tỷ; fees 15m → P&L ≈ MTM change − buys − fees
    mtm_start = Decimal("12072000000")
    mtm_end = Decimal("22144545000")
    buy = Decimal("10010000000")
    fees = Decimal("15015000")
    pnl = daily_symbol_pnl(
        mtm_start=mtm_start,
        mtm_end=mtm_end,
        buy_notional=buy,
        fees=fees,
    )
    # Economic P&L is small vs a false +10 tỷ from MTM alone
    assert abs(pnl) < Decimal("500000000")  # < 0.5 tỷ
    assert pnl != mtm_end - mtm_start  # must subtract buys


def test_flat_hold_price_up() -> None:
    """No trades: P&L = MTM_end − MTM_start."""
    pnl = daily_symbol_pnl(mtm_start=1_000_000_000, mtm_end=1_050_000_000)
    assert pnl == Decimal("50000000")


def test_sell_day() -> None:
    """Sells add cash; MTM drops by sold shares."""
    pnl = daily_symbol_pnl(
        mtm_start=2_000_000_000,
        mtm_end=1_000_000_000,
        sell_notional=1_020_000_000,
        fees=3_000_000,
    )
    # 1e9 − 2e9 + 1.02e9 − 3e6 = +17e6
    assert pnl == Decimal("17000000")
