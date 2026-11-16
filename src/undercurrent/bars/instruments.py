"""Per-instrument tick / multiplier from market_rules (F003)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from undercurrent.market_rules.loader import load_market_rules
from undercurrent.market_rules.rules import tick_size
from undercurrent.providers.neo.mapper import is_futures_symbol


@dataclass(frozen=True, slots=True)
class InstrumentSpec:
    market: str  # HOSE | FU
    tick: float
    multiplier: float  # 1 equity; futures VND per index point


def futures_multiplier(config: dict[str, Any] | None = None) -> float:
    cfg = config if config is not None else load_market_rules()
    return float(cfg.get("futures_multiplier_vnd_per_point") or 100_000)


def spec_for_symbol(
    symbol: str,
    *,
    last_px: float | None = None,
    config: dict[str, Any] | None = None,
) -> InstrumentSpec:
    cfg = config if config is not None else load_market_rules()
    if is_futures_symbol(symbol):
        tick = float(tick_size("FUTURE", last_px or 1.0, config=cfg))
        return InstrumentSpec(market="FU", tick=tick, multiplier=futures_multiplier(cfg))
    px = Decimal(str(last_px if last_px is not None else 50_000))
    tick = float(tick_size("HOSE", px, config=cfg))
    return InstrumentSpec(market="HOSE", tick=tick, multiplier=1.0)
