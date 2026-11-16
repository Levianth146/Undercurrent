"""FORMULAS N/A — SSI ssi-sdk 3 snake_case → ref.daily_bar shapes."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from undercurrent.normalize.models import DailyBar


def _dec(v: Any) -> Decimal | None:
    if v is None or v == "":
        return None
    return Decimal(str(v))


def _intish(v: Any) -> int | None:
    if v is None or v == "":
        return None
    return int(Decimal(str(v)))


def parse_trading_date(raw: str) -> date:
    """Parse SSI trading_date `YYYY/MM/DD` (also accept `-`)."""
    parts = raw.strip().replace("-", "/").split("/")
    return date(int(parts[0]), int(parts[1]), int(parts[2]))


def map_equity_daily(row: dict[str, Any], *, provider: str = "SSI") -> DailyBar:
    """Map SSI equity daily row.

    ``total_foreign_buy_value`` / ``total_foreign_sell_value`` → foreign_*_val (VND).
    ``total_foreign_buy`` / ``total_foreign_sell`` are SHARES → meta only.
    """
    buy_val = _dec(row.get("total_foreign_buy_value"))
    sell_val = _dec(row.get("total_foreign_sell_value"))
    buy_vol = _intish(row.get("total_foreign_buy"))
    sell_vol = _intish(row.get("total_foreign_sell"))
    net: Decimal | None = None
    if buy_val is not None and sell_val is not None:
        net = buy_val - sell_val
    meta: dict[str, object] = {}
    if buy_vol is not None:
        meta["foreign_buy_vol"] = buy_vol
    if sell_vol is not None:
        meta["foreign_sell_vol"] = sell_vol
    return DailyBar(
        symbol=str(row["symbol"]).upper(),
        session_date=parse_trading_date(str(row["trading_date"])),
        provider=provider,
        open_px=_dec(row.get("open_price")),
        high_px=_dec(row.get("highest_price") or row.get("high_price")),
        low_px=_dec(row.get("lowest_price") or row.get("low_price")),
        close_px=_dec(row.get("close_price")),
        volume=_intish(row.get("total_match")),
        value_vnd=_dec(row.get("total_match_value")),
        foreign_buy_val=buy_val,
        foreign_sell_val=sell_val,
        foreign_net_val=net,
        meta=meta or None,
    )


def map_index_daily(row: dict[str, Any], *, provider: str = "SSI") -> DailyBar:
    """Index: index_value only; buy/sell NULL (never 0); net from net_purchases_foreign_value."""
    meta: dict[str, object] = {}
    for k in ("total_prop_trading_buy", "total_prop_trading_sell"):
        if k in row:
            meta[k] = row[k]
    net = _dec(row.get("net_purchases_foreign_value"))
    close = _dec(row.get("index_value") or row.get("close_price"))
    return DailyBar(
        symbol=str(row["symbol"]).upper(),
        session_date=parse_trading_date(str(row["trading_date"])),
        provider=provider,
        open_px=None,
        high_px=None,
        low_px=None,
        close_px=close,
        volume=_intish(row.get("total_match")),
        value_vnd=_dec(row.get("total_match_value")),
        foreign_buy_val=None,
        foreign_sell_val=None,
        foreign_net_val=net,
        meta=meta or None,
    )
