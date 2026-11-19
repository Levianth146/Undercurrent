"""Integer VND helpers for hot loops (Decimal only at I/O boundaries).

Equities: prices are whole VND. Futures: ×10 (one decimal on the wire → int ticks).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def vnd_int(x: Decimal | float | int | None) -> int | None:
    """Round-half-up to integer VND (None-safe)."""
    if x is None:
        return None
    if isinstance(x, int):
        return x
    d = x if isinstance(x, Decimal) else Decimal(str(x))
    return int(d.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def fut_ticks(x: Decimal | float | int | None) -> int | None:
    """Future price as integer ticks (wire ×10)."""
    if x is None:
        return None
    if isinstance(x, int):
        return x
    d = x if isinstance(x, Decimal) else Decimal(str(x))
    return int((d * 10).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def as_float(x: int | float | None) -> float | None:
    if x is None:
        return None
    return float(x)


def dec_from_vnd(x: int | None) -> Decimal | None:
    if x is None:
        return None
    return Decimal(x)
