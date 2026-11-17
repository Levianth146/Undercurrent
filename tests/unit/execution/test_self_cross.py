"""FORMULAS §S1c SELF_CROSS check."""

from decimal import Decimal

from undercurrent.execution.pretrade import default_paths, load_fees, load_limits, run_limit_gate
from undercurrent.risk.portfolio import Holding, PortfolioView


def test_self_cross_reject_when_opposite_working() -> None:
    lp, fp, _ = default_paths()
    limits, fees = load_limits(lp), load_fees(fp)
    port = PortfolioView(
        cash_vnd=Decimal("1e12"),
        holdings=(Holding("VIC", 10000, 0),),
    )
    checks = run_limit_gate(
        side="SELL",
        symbol="VIC",
        Q=100,
        p_ref=Decimal("100"),
        notional=Decimal("10000"),
        p_hat=Decimal("100"),
        flags=[],
        data_missing=False,
        band_breach=False,
        limits=limits,
        fees=fees,
        portfolio=port,
        adv20_vnd=Decimal("1e12"),
        mid=Decimal("100"),
        opposite_working=True,
    )
    sc = next(c for c in checks if c.name == "SELF_CROSS")
    assert sc.severity == "REJECT"
