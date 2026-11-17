"""FORMULAS §R beta + stress."""

from decimal import Decimal

from undercurrent.risk.stress import estimate_beta, spread_double_exit_cost, stress_delta_nav


def test_beta_default_short_full() -> None:
    # <60 pairs → DEFAULT
    closes = [100.0 + i * 0.1 for i in range(30)]
    idx = [1000.0 + i * 0.2 for i in range(30)]
    b = estimate_beta(symbol="VIC", equity_closes=closes, index_values=idx)
    assert b.flag == "BETA_DEFAULT"
    assert b.beta == 1.0

    closes = [100.0 + i * 0.1 for i in range(80)]
    idx = [1000.0 + i * 0.05 for i in range(80)]
    b2 = estimate_beta(symbol="VIC", equity_closes=closes, index_values=idx)
    assert b2.flag == "BETA_SHORT"
    assert b2.n_sessions >= 60

    closes = [100.0 + i * 0.1 for i in range(130)]
    idx = [1000.0 + i * 0.05 for i in range(130)]
    b3 = estimate_beta(symbol="VIC", equity_closes=closes, index_values=idx)
    assert b3.flag is None


def test_stress_and_spread() -> None:
    pos = {"VIC": Decimal("1000000")}
    d = stress_delta_nav(positions_vnd=pos, betas={"VIC": 1.2}, shock=-0.05)
    assert d == Decimal("1000000") * Decimal("1.2") * Decimal("-0.05")
    c = spread_double_exit_cost(positions_vnd=pos, spread_bps={"VIC": 20.0})
    assert c == Decimal("1000000") * Decimal("20") / Decimal(2) / Decimal(10000)
