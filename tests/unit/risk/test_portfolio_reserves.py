"""§S1b reserves / available_cash / sellable."""

from decimal import Decimal

from undercurrent.execution.simulator import buy_reserve_vnd, p_hat_hi
from undercurrent.risk.portfolio import SimPortfolioProvider


def test_available_cash_and_p_hat_hi() -> None:
    p = SimPortfolioProvider(path="configs/portfolio_init.yaml")
    p.load()
    mid = Decimal("100")
    ph = p_hat_hi(mid_dec=mid, side="BUY", i_hi_bps=30.34)
    assert ph == mid * (Decimal(1) + Decimal("30.34") / Decimal(10000))
    r = buy_reserve_vnd(qty=1000, p_hat=ph, fee_rate=0.0015)
    p.reserve_buy(1, r)
    view = p.get()
    assert view is not None
    assert view.available_cash == view.cash_vnd - r
    p.on_fill_buy(
        order_id=1,
        symbol="VIC",
        qty=100,
        notional=Decimal("10000"),
        fee=Decimal("15"),
        reserve_remaining=r * Decimal("0.9"),
    )
    view2 = p.get()
    assert view2 is not None
    assert view2.cash_vnd == view.cash_vnd - Decimal("10015")
    p.release(1)
    assert p.get().available_cash == p.get().cash_vnd  # type: ignore[union-attr]


def test_sellable_reserve() -> None:
    p = SimPortfolioProvider(path="configs/portfolio_init.yaml")
    p.load()
    p.reserve_sell(2, "VIC", 500)
    v = p.get()
    assert v is not None
    assert v.sellable("VIC") == v.settled("VIC") - 500
