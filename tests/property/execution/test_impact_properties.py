"""Property: impact nondecreasing in Q; BUY/SELL cost symmetry on mirror."""

from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from undercurrent.execution.impact import sqrt_impact


@given(q=st.integers(min_value=100, max_value=100_000))
@settings(max_examples=30)
def test_impact_nondecreasing_in_q(q: int) -> None:
    a = sqrt_impact(
        Q=q,
        mid=Decimal("100000"),
        spread_bps=5.0,
        sigma_d=0.02,
        adv20_shares=1_000_000,
    )
    b = sqrt_impact(
        Q=q + 100,
        mid=Decimal("100000"),
        spread_bps=5.0,
        sigma_d=0.02,
        adv20_shares=1_000_000,
    )
    assert b.impact_bps[0] >= a.impact_bps[0] - 1e-9
    assert b.impact_bps[1] >= a.impact_bps[1] - 1e-9


def test_buy_sell_signed_cost_magnitude_symmetric() -> None:
    kwargs = dict(
        Q=5000,
        mid=Decimal("100000"),
        spread_bps=8.0,
        sigma_d=0.015,
        adv20_shares=500_000,
        kappa=(0.5, 1.0),
    )
    buy = sqrt_impact(side="BUY", **kwargs)  # type: ignore[arg-type]
    sell = sqrt_impact(side="SELL", **kwargs)  # type: ignore[arg-type]
    assert abs(buy.impact_bps[0] - sell.impact_bps[0]) < 1e-9
    assert buy.cost_vnd[0] == sell.cost_vnd[0]
