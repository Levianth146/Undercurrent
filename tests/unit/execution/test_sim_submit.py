"""User submit gate + P̂_hi reserve (§S1b)."""

from decimal import Decimal

from undercurrent.execution.simulator import buy_reserve_vnd, p_hat_hi


def test_p_hat_hi_uses_mid_not_p_ref() -> None:
    mid = Decimal("100")
    # I_hi = 30 bps → P̂_hi = 100 * (1 + 0.003) = 100.3
    ph = p_hat_hi(mid_dec=mid, side="BUY", i_hi_bps=30.0)
    assert ph == Decimal("100.3")
    # Using P_ref=a1=101 would wrongly inflate — we assert mid-based
    assert ph < Decimal("101")


def test_buy_reserve_formula() -> None:
    ph = Decimal("100.3")
    r = buy_reserve_vnd(qty=1000, p_hat=ph, fee_rate=0.0015)
    assert r == Decimal(1000) * ph * Decimal("1.0015")
