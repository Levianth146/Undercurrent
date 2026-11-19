"""FORMULAS N/A — VN market rules: tick, band, phase, lot (configs/market_rules.yaml)."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.market_rules.loader import load_market_rules

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _cfg(config: dict[str, Any] | None = None) -> dict[str, Any]:
    return config if config is not None else load_market_rules()


def exchange_for_symbol(
    symbol: str,
    session_date: date,
    *,
    current_exchange: str | None = None,
    config: dict[str, Any] | None = None,
) -> str:
    """Resolve listing board on session_date via exchange_history, else current_exchange."""
    cfg = _cfg(config)
    hist = (cfg.get("exchange_history") or {}).get(symbol.upper())
    if hist:
        for row in hist:
            until = date.fromisoformat(str(row["until"]))
            if session_date <= until:
                return str(row["exchange"])
    if current_exchange:
        return current_exchange
    raise KeyError(f"no exchange for {symbol} on {session_date}")


def tick_size(
    exchange: str,
    price: Decimal | float | int,
    *,
    config: dict[str, Any] | None = None,
) -> Decimal:
    cfg = _cfg(config)
    px = Decimal(str(price))
    if exchange.upper() in {"HNX_DERIV", "FUTURE", "FUTURE_INDEX"}:
        return Decimal(str(cfg["tick_size"]["FUTURE_INDEX_POINTS"]))
    ladder = cfg["tick_size"].get(exchange.upper())
    if ladder is None:
        raise KeyError(f"no tick ladder for {exchange}")
    for band in ladder:
        below = band.get("below")
        tick = Decimal(str(band["tick"]))
        if below is None or px < Decimal(str(below)):
            return tick
    return Decimal(str(ladder[-1]["tick"]))


def round_to_tick(
    exchange: str,
    price: Decimal | float | int,
    *,
    config: dict[str, Any] | None = None,
) -> Decimal:
    tick = tick_size(exchange, price, config=config)
    px = Decimal(str(price))
    if tick <= 0:
        return px
    # Round to nearest tick
    n = (px / tick).to_integral_value(rounding=ROUND_HALF_UP)
    return (n * tick).quantize(tick)


def price_band_pct(
    exchange: str,
    *,
    config: dict[str, Any] | None = None,
) -> Decimal:
    cfg = _cfg(config)
    bands = cfg["price_band"]
    key = exchange.upper()
    if key == "HNX_DERIV":
        key = "FUTURE"
    if key not in bands:
        raise KeyError(f"no price band for {exchange}")
    return Decimal(str(bands[key]))


def price_band_for_symbol(
    symbol: str,
    session_date: date,
    *,
    current_exchange: str | None = None,
    config: dict[str, Any] | None = None,
) -> Decimal:
    ex = exchange_for_symbol(symbol, session_date, current_exchange=current_exchange, config=config)
    return price_band_pct(ex, config=config)


def lot_size(*, config: dict[str, Any] | None = None) -> int:
    return int(_cfg(config).get("lot_size", 100))


def round_lot(qty: int, *, config: dict[str, Any] | None = None) -> int:
    lot = lot_size(config=config)
    if lot <= 0:
        return qty
    return (qty // lot) * lot


def _parse_hhmm(s: str) -> time:
    hh, mm = s.split(":")
    return time(int(hh), int(mm))


# Parsed once per config object — session_phase_at is on the engine hot path.
_PHASE_CACHE: dict[int, tuple[frozenset[date], dict[str, list[tuple[str, time, time]]]]] = {}


def _phase_tables(
    cfg: dict[str, Any],
) -> tuple[frozenset[date], dict[str, list[tuple[str, time, time]]]]:
    key = id(cfg)
    hit = _PHASE_CACHE.get(key)
    if hit is not None:
        return hit
    holidays = frozenset(date.fromisoformat(str(h)) for h in (cfg.get("holidays") or []))
    tables: dict[str, list[tuple[str, time, time]]] = {}
    for mkt, rows in (cfg.get("sessions") or {}).items():
        tables[str(mkt).upper()] = [
            (str(row[0]), _parse_hhmm(row[1]), _parse_hhmm(row[2])) for row in rows
        ]
    _PHASE_CACHE[key] = (holidays, tables)
    return _PHASE_CACHE[key]


def session_phase_at(
    market: str,
    ts: datetime,
    *,
    config: dict[str, Any] | None = None,
) -> str | None:
    """Clock-based phase for a market (HOSE/HNX/FUTURE/…). None on holiday/non-match."""
    cfg = _cfg(config)
    local = ts.astimezone(HCM) if ts.tzinfo else ts.replace(tzinfo=HCM)
    holidays, tables = _phase_tables(cfg)
    if local.date() in holidays:
        return None
    key = market.upper()
    if key == "FU":
        key = "FUTURE"
    sessions = tables.get(key)
    if not sessions:
        return None
    t = local.time()
    for phase, start, end in sessions:
        if start <= t < end:
            return phase
    return "CLOSED"


def is_continuous_phase(phase: str | None, *, config: dict[str, Any] | None = None) -> bool:
    if phase is None:
        return False
    cont = _cfg(config).get("continuous_phases") or ["CONT_AM", "CONT_PM"]
    return phase in cont


def is_auction_phase(phase: str | None) -> bool:
    return phase in {"ATO", "ATC"}


def is_trading_day(d: date, *, config: dict[str, Any] | None = None) -> bool:
    """Weekday and not in configs/market_rules.yaml holidays."""
    cfg = _cfg(config)
    if d.weekday() >= 5:
        return False
    holidays = {date.fromisoformat(str(h)) for h in (cfg.get("holidays") or [])}
    return d not in holidays


def add_trading_days(
    d: date,
    n: int,
    *,
    config: dict[str, Any] | None = None,
) -> date:
    """Advance (n>0) or rewind (n<0) by |n| trading days (settlement_days / T+2)."""
    if n == 0:
        return d
    step = 1 if n > 0 else -1
    left = abs(n)
    cur = d
    while left > 0:
        cur = date.fromordinal(cur.toordinal() + step)
        if is_trading_day(cur, config=config):
            left -= 1
    return cur


def settle_date(
    trade_date: date,
    *,
    config: dict[str, Any] | None = None,
) -> date:
    """T+N settle date using settlement_days from market_rules (default 2)."""
    cfg = _cfg(config)
    n = int(cfg.get("settlement_days", 2))
    return add_trading_days(trade_date, n, config=config)



def ticks_between(
    exchange: str,
    p_low: Decimal | float | int,
    p_high: Decimal | float | int,
    *,
    config: dict[str, Any] | None = None,
) -> int:
    """FORMULAS §B5b — tick steps between two prices via §0.1 ladder (not (p−a1)/tick)."""
    lo = Decimal(str(p_low))
    hi = Decimal(str(p_high))
    if lo > hi:
        lo, hi = hi, lo
    if lo == hi:
        return 0
    steps = 0
    px = lo
    # Bound iterations: VN equity ladder never needs millions of ticks for sane prices
    for _ in range(10_000_000):
        if px >= hi:
            break
        tick = tick_size(exchange, px, config=config)
        if tick <= 0:
            msg = f"non-positive tick at price {px} on {exchange}"
            raise ValueError(msg)
        nxt = px + tick
        steps += 1
        if nxt >= hi:
            break
        px = nxt
    else:
        msg = "ticks_between exceeded iteration budget"
        raise RuntimeError(msg)
    return steps
