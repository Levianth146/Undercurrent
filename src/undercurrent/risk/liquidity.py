"""FORMULAS §R — liquidity days."""

from __future__ import annotations

from decimal import Decimal


def liquidity_days(
    *,
    qty: int,
    price: Decimal,
    rho: float,
    adv20_vnd: Decimal,
) -> float | None:
    """LD_i = |q|·P / (ρ·ADV20_vnd)."""
    if rho <= 0 or adv20_vnd <= 0:
        return None
    return float(abs(qty) * price / (Decimal(str(rho)) * adv20_vnd))
