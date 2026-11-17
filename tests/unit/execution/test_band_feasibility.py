"""FORMULAS §C4 — band feasibility."""

from decimal import Decimal

from undercurrent.execution.impact import sqrt_impact


def test_band_breach_buy() -> None:
    r = sqrt_impact(
        Q=10_000_000,
        mid=Decimal("100000"),
        spread_bps=10.0,
        sigma_d=0.05,
        adv20_shares=1000,
        side="BUY",
        ceil_px=Decimal("100100"),
        floor_px=Decimal("90000"),
    )
    assert r.band_breach_likely is True
