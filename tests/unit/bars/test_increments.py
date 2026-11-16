"""Bar trade/foreign increments from Δ cum fields."""

from __future__ import annotations

import pytest

from undercurrent.bars.builder import interval_increments


def test_vol_val_vwap_hand() -> None:
    # prev cum 1000/50_000_000 → cur 1100/55_500_000
    # Δvol=100, Δval=5_500_000, VWAP=55000
    r = interval_increments(
        prev_cum_vol=1000,
        prev_cum_val=50_000_000.0,
        cur_cum_vol=1100,
        cur_cum_val=55_500_000.0,
        prev_f_buy_vol=10,
        prev_f_sell_vol=5,
        cur_f_buy_vol=12,
        cur_f_sell_vol=5,
    )
    assert r.vol == 100
    assert r.val == pytest.approx(5_500_000.0)
    assert r.vwap == pytest.approx(55_000.0)
    assert r.f_buy_val == pytest.approx(2 * 55_000.0)
    assert r.f_sell_val == pytest.approx(0.0)
    assert r.cum_reset is False


def test_close_vol_ignored() -> None:
    # Only cum fields matter — closeVol not an argument
    r = interval_increments(
        prev_cum_vol=100,
        prev_cum_val=1_000_000.0,
        cur_cum_vol=100,
        cur_cum_val=1_000_000.0,
        prev_f_buy_vol=1,
        prev_f_sell_vol=1,
        cur_f_buy_vol=1,
        cur_f_sell_vol=1,
    )
    assert r.vol == 0
    assert r.vwap is None


def test_cum_reset_none() -> None:
    r = interval_increments(
        prev_cum_vol=1000,
        prev_cum_val=1e6,
        cur_cum_vol=900,
        cur_cum_val=0.9e6,
        prev_f_buy_vol=10,
        prev_f_sell_vol=5,
        cur_f_buy_vol=8,
        cur_f_sell_vol=5,
    )
    assert r.cum_reset is True
    assert r.vol is None
    assert r.f_buy_val is None


def test_futures_foreign_uses_multiplier() -> None:
    # Δcontracts=2 × last_px points 1850 × 100_000 → f_buy_val (cum_val already VND)
    r = interval_increments(
        prev_cum_vol=100,
        prev_cum_val=100 * 1850.0 * 100_000.0,
        cur_cum_vol=102,
        cur_cum_val=102 * 1850.0 * 100_000.0,
        prev_f_buy_vol=10,
        prev_f_sell_vol=5,
        cur_f_buy_vol=12,
        cur_f_sell_vol=5,
        last_px=1850.0,
        multiplier=100_000.0,
    )
    assert r.f_buy_vol == 2
    assert r.f_buy_val == pytest.approx(2 * 1850.0 * 100_000.0)
