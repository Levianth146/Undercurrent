"""FORMULAS §R — weights, HHI, TopK."""

from __future__ import annotations

from decimal import Decimal


def nav(cash: Decimal, positions_vnd: dict[str, Decimal]) -> Decimal:
    return cash + sum(positions_vnd.values(), Decimal(0))


def weights(cash: Decimal, positions_vnd: dict[str, Decimal]) -> dict[str, float]:
    n = nav(cash, positions_vnd)
    if n <= 0:
        return {k: 0.0 for k in positions_vnd}
    return {k: float(v / n) for k, v in positions_vnd.items()}


def hhi(w: dict[str, float]) -> float:
    return float(sum(x * x for x in w.values()))


def top_k(w: dict[str, float], k: int = 3) -> float:
    vals = sorted(w.values(), reverse=True)
    return float(sum(vals[:k]))
