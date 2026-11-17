"""FORMULAS §R — beta OLS and portfolio stress shocks."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from math import log


@dataclass(frozen=True, slots=True)
class BetaEstimate:
    symbol: str
    beta: float
    n_sessions: int
    flag: str | None  # None | BETA_SHORT | BETA_DEFAULT


def _log_returns(closes: Sequence[float]) -> list[float]:
    out: list[float] = []
    for i in range(1, len(closes)):
        a, b = closes[i - 1], closes[i]
        if a > 0 and b > 0:
            out.append(log(b / a))
    return out


def ols_beta(y: Sequence[float], x: Sequence[float]) -> float | None:
    n = min(len(y), len(x))
    if n < 2:
        return None
    ys = list(y[-n:])
    xs = list(x[-n:])
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    var_x = sum((v - mean_x) ** 2 for v in xs)
    if var_x <= 0:
        return None
    cov = sum((xs[i] - mean_x) * (ys[i] - mean_y) for i in range(n))
    return cov / var_x


def estimate_beta(
    *,
    symbol: str,
    equity_closes: Sequence[float],
    index_values: Sequence[float],
    target_sessions: int = 120,
) -> BetaEstimate:
    """FORMULAS §R — target 120; <60 → BETA_DEFAULT; 60–119 → BETA_SHORT."""
    r_e = _log_returns(list(equity_closes)[-(target_sessions + 1) :])
    r_i = _log_returns(list(index_values)[-(target_sessions + 1) :])
    n = min(len(r_e), len(r_i))
    if n < 60:
        return BetaEstimate(symbol=symbol, beta=1.0, n_sessions=n, flag="BETA_DEFAULT")
    beta = ols_beta(r_e[-n:], r_i[-n:])
    if beta is None:
        return BetaEstimate(symbol=symbol, beta=1.0, n_sessions=n, flag="BETA_DEFAULT")
    flag = "BETA_SHORT" if n < 120 else None
    return BetaEstimate(symbol=symbol, beta=float(beta), n_sessions=n, flag=flag)


def stress_delta_nav(
    *,
    positions_vnd: dict[str, Decimal],
    betas: dict[str, float],
    shock: float,
) -> Decimal:
    """ΔNAV = Σ q_i·P_i·β_i·shock for shock in {-0.05,-0.10,-0.15}."""
    total = Decimal(0)
    for sym, vnd in positions_vnd.items():
        b = Decimal(str(betas.get(sym, 1.0)))
        total += vnd * b * Decimal(str(shock))
    return total


def spread_double_exit_cost(
    *,
    positions_vnd: dict[str, Decimal],
    spread_bps: dict[str, float],
) -> Decimal:
    """Σ |q_i|·P_i · spread_bps_i / 2 / 1e4."""
    total = Decimal(0)
    for sym, vnd in positions_vnd.items():
        sb = Decimal(str(spread_bps.get(sym, 0.0)))
        total += abs(vnd) * sb / Decimal(2) / Decimal(10000)
    return total


__all__ = [
    "BetaEstimate",
    "estimate_beta",
    "ols_beta",
    "spread_double_exit_cost",
    "stress_delta_nav",
]
