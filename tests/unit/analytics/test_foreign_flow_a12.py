"""FORMULAS §A1–A2 / §A9 — hand fixtures."""

from __future__ import annotations

from undercurrent.analytics.foreign_flow import dnfv_from_bar, fshare


def test_dnfv_from_bar_values() -> None:
    # ΔNFV = 1e9 − 4e8 = 6e8
    assert dnfv_from_bar(1_000_000_000.0, 400_000_000.0) == 600_000_000.0


def test_dnfv_missing_data_flags() -> None:
    for flag in ("FOREIGN_SEED", "PARTIAL", "FEED_GAP", "NO_DATA", "CUM_RESET"):
        assert dnfv_from_bar(1.0, 0.0, quality_flags=[flag]) is None


def test_dnfv_no_trade_zero() -> None:
    assert dnfv_from_bar(None, None, quality_flags=["no_trade"]) == 0.0
    assert dnfv_from_bar(0.0, 0.0, no_trade=True) == 0.0


def test_fshare_none_when_val_zero() -> None:
    import pytest

    assert fshare(100.0, 50.0, 0.0) is None
    # (100+50)/(1000+ε) ≈ 0.15
    assert fshare(100.0, 50.0, 1000.0) == pytest.approx(0.15, rel=1e-9)
