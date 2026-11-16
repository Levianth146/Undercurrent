"""FORMULAS §B5b — tick-table distance across HOSE bands (never (p−a1)/single_tick)."""

from __future__ import annotations

from undercurrent.market_rules import ticks_between


def test_same_price_zero() -> None:
    assert ticks_between("HOSE", 21150, 21150) == 0


def test_hose_within_mid_band() -> None:
    # tick=50 for [10k, 50k); 21100 → 21150 = 1 step
    assert ticks_between("HOSE", 21100, 21150) == 1
    # 21100 → 21200 = 2 steps
    assert ticks_between("HOSE", 21100, 21200) == 2


def test_hose_across_10k_boundary() -> None:
    # Hand oracle: 9990 → 10050
    # band <10k tick=10: 9990 → 10000 = 1 step
    # band ≥10k tick=50: 10000 → 10050 = 1 step
    # total = 2  (NOT (10050-9990)/10 = 6, NOR /50 = 1.2)
    assert ticks_between("HOSE", 9990, 10050) == 2


def test_hose_across_50k_boundary() -> None:
    # Hand oracle: 49950 → 50100
    # [10k,50k) tick=50: 49950 → 50000 = 1 step
    # ≥50k tick=100: 50000 → 50100 = 1 step
    # total = 2  (NOT (50100-49950)/50 = 3)
    assert ticks_between("HOSE", 49950, 50100) == 2


def test_order_independent() -> None:
    assert ticks_between("HOSE", 10050, 9990) == ticks_between("HOSE", 9990, 10050)


def test_futures_tick_point_one() -> None:
    # FUTURE_INDEX tick 0.1: 1859.5 → 1859.8 = 3 steps
    assert ticks_between("FUTURE", 1859.5, 1859.8) == 3


def test_hnx_flat_tick_100() -> None:
    # HNX tick always 100: 12000 → 12300 = 3
    assert ticks_between("HNX", 12000, 12300) == 3
