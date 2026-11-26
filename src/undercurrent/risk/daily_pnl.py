"""Daily mark-to-market P&L for simulated portfolios.

Day P&L = NAV_end − NAV_start − external_cash.
Per-symbol = MTM_end − MTM_start − buys + sells − fees.

Identity: Σ per-symbol P&L + external_cash == NAV_end − NAV_start
(when external_cash is non-trading deposits/withdrawals; trade cash
cancels inside the per-symbol formula).
"""

from __future__ import annotations

from decimal import Decimal


def daily_symbol_pnl(
    *,
    mtm_start: Decimal | float | int | str,
    mtm_end: Decimal | float | int | str,
    buy_notional: Decimal | float | int | str = 0,
    sell_notional: Decimal | float | int | str = 0,
    fees: Decimal | float | int | str = 0,
) -> Decimal:
    """Per-symbol session P&L: MTM_end − MTM_start − buys + sells − fees."""
    start = Decimal(str(mtm_start))
    end = Decimal(str(mtm_end))
    buys = Decimal(str(buy_notional))
    sells = Decimal(str(sell_notional))
    fee = Decimal(str(fees))
    return end - start - buys + sells - fee


def daily_nav_pnl(
    *,
    nav_start: Decimal | float | int | str,
    nav_end: Decimal | float | int | str,
    external_cash: Decimal | float | int | str = 0,
) -> Decimal:
    """Day P&L = NAV_end − NAV_start − external cash (deposits/withdrawals)."""
    return (
        Decimal(str(nav_end))
        - Decimal(str(nav_start))
        - Decimal(str(external_cash))
    )


__all__ = ["daily_symbol_pnl", "daily_nav_pnl"]
