"""FORMULAS §C3 — sqrt impact."""

from decimal import Decimal

from undercurrent.execution.impact import sqrt_impact


def test_impact_range_kappa() -> None:
    r = sqrt_impact(
        Q=10000,
        mid=Decimal("100000"),
        spread_bps=10.0,
        sigma_d=0.02,
        adv20_shares=1_000_000,
        kappa=(0.5, 1.0),
    )
    assert r.impact_bps[0] < r.impact_bps[1]
    assert r.cost_vnd[0] < r.cost_vnd[1]


def test_zero_adv_still_returns() -> None:
    r = sqrt_impact(
        Q=100,
        mid=Decimal("100"),
        spread_bps=4.0,
        sigma_d=0.01,
        adv20_shares=0.0,
    )
    assert r.impact_bps[0] == r.impact_bps[1] == 2.0
