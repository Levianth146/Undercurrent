"""Live portfolio re-check at submit."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, cast

from undercurrent.api.sim_gate import portfolio_checks_live
from undercurrent.execution.pretrade import LimitCheck, PretradeResult
from undercurrent.risk.portfolio import Holding, PortfolioView


def _fees() -> Any:
    class F:
        buy_fee_rate = 0.0015
        sell_fee_rate = 0.0015
        sell_tax_rate = 0.001

    return F()


def _result(**kwargs: Any) -> PretradeResult:
    base = dict(
        Q=1000,
        Q_vis=1000,
        pct_vis=1.0,
        VWAP_vis=Decimal("45000"),
        cost_vis_bps=5.0,
        impact_bps=(10.0, 20.0),
        cost_vnd=(Decimal("1000"), Decimal("2000")),
        minutes=5,
        days=0.1,
        flags=[],
        checks=[
            LimitCheck("CASH", "PASS", 1, 1, "old"),
            LimitCheck("PARTICIPATION_ADV", "PASS", 0.01, {}, "keep"),
        ],
        overall="PASS",
        inputs_echo={},
        data_as_of="",
        source="NEO",
        history_source="SSI",
        integrity={},
        result_hash="h",
        config_hash="c",
    )
    base.update(kwargs)
    return PretradeResult(**cast(Any, base))


def test_self_cross_rejects() -> None:
    checks = portfolio_checks_live(
        side="BUY",
        symbol="VIC",
        Q=100,
        mid=Decimal("45000"),
        impact_hi_bps=20.0,
        fees=_fees(),
        portfolio=PortfolioView(cash_vnd=Decimal("1e12")),
        opposite_working=True,
    )
    sc = next(c for c in checks if c.name == "SELF_CROSS")
    assert sc.severity == "REJECT"


def test_cash_uses_available_with_reserves() -> None:
    view = PortfolioView(
        cash_vnd=Decimal("100000000"),
        open_buy_reserves_vnd=Decimal("90000000"),
        holdings=(),
    )
    # need ≈ 100 * 45000 * 1.002 ≈ 4.5e6 — available = 10M → PASS
    checks = portfolio_checks_live(
        side="BUY",
        symbol="VIC",
        Q=100,
        mid=Decimal("45000"),
        impact_hi_bps=20.0,
        fees=_fees(),
        portfolio=view,
        opposite_working=False,
    )
    cash = next(c for c in checks if c.name == "CASH")
    assert cash.severity == "PASS"
    assert float(cash.measured) == float(view.available_cash)

    # drain reserves so available < need
    view2 = PortfolioView(
        cash_vnd=Decimal("100000000"),
        open_buy_reserves_vnd=Decimal("99000000"),
        holdings=(),
    )
    checks2 = portfolio_checks_live(
        side="BUY",
        symbol="VIC",
        Q=1000,
        mid=Decimal("45000"),
        impact_hi_bps=20.0,
        fees=_fees(),
        portfolio=view2,
        opposite_working=False,
    )
    assert next(c for c in checks2 if c.name == "CASH").severity == "REJECT"


def test_sellable_and_restricted() -> None:
    view = PortfolioView(
        cash_vnd=Decimal("1e12"),
        holdings=(Holding("VIC", settled_qty=50, unsettled_qty=0),),
        open_sell_reserves={"VIC": 10},
        restricted=frozenset({"FLC"}),
    )
    checks = portfolio_checks_live(
        side="SELL",
        symbol="VIC",
        Q=50,
        mid=Decimal("45000"),
        impact_hi_bps=10.0,
        fees=_fees(),
        portfolio=view,
        opposite_working=False,
    )
    assert next(c for c in checks if c.name == "SELLABLE").severity == "REJECT"  # 50-10=40

    checks_r = portfolio_checks_live(
        side="BUY",
        symbol="FLC",
        Q=100,
        mid=Decimal("10000"),
        impact_hi_bps=10.0,
        fees=_fees(),
        portfolio=view,
        opposite_working=False,
    )
    assert next(c for c in checks_r if c.name == "RESTRICTED").severity == "REJECT"
