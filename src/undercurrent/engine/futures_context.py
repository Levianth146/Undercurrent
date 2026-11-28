"""Resolve front-month futures context for Module A alerts (FORMULAS §A10)."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

from undercurrent.analytics.alerts import FuturesContext
from undercurrent.bars.builder import BarRow
from undercurrent.collector.bronze_writer import read_bronze_file
from undercurrent.collector.universe import pick_front_next_futures
from undercurrent.providers.neo.mapper import (
    is_futures_oi_snapshot,
    iter_fu_stock_detail_rows,
)

# One bar resolution only, the one Module A runs on: the 15 s and 60 s series carry the
# same flow, so adding both counts it twice (foreign-flow-v5).
CONTEXT_BAR_SEC = 60


def _rest_snapshot_paths(bronze_root: Path, session_date: str) -> list[Path]:
    day = bronze_root / session_date / "NEO"
    if not day.is_dir():
        return []
    return sorted(day.glob("rest_snapshot-*.jsonl.zst"))


def latest_futures_detail_rows(
    bronze_root: Path, session_date: str
) -> list[dict[str, Any]]:
    """Latest futures_oi / futures_fallback REST body content rows for the day."""
    latest: tuple[datetime, list[dict[str, Any]]] | None = None
    for path in _rest_snapshot_paths(bronze_root, session_date):
        for rec in read_bronze_file(path):
            if not isinstance(rec, dict):
                continue
            pl = rec.get("payload_json")
            if not isinstance(pl, dict) or not is_futures_oi_snapshot(pl):
                continue
            rows = iter_fu_stock_detail_rows(pl)
            if not rows:
                continue
            recv = rec.get("recv_ts")
            if isinstance(recv, str):
                ts = datetime.fromisoformat(recv.replace("Z", "+00:00"))
            elif isinstance(recv, datetime):
                ts = recv
            else:
                continue
            if latest is None or ts >= latest[0]:
                latest = (ts, rows)
    return list(latest[1]) if latest else []


def resolve_front_month(
    *,
    session_date: date,
    universe_futures: list[str],
    detail_rows: list[dict[str, Any]],
) -> str | None:
    """Smallest lastTradingDate ≥ session_date; prefer REST dates, else universe order."""
    if detail_rows:
        picked = pick_front_next_futures(
            {"data": {"content": detail_rows}}, today=session_date
        )
        if picked:
            return picked[0].code
    return universe_futures[0] if universe_futures else None


def net_over_bars(bars: Sequence[BarRow], *, symbol: str) -> tuple[float | None, float | None]:
    """Σ(Δbuy−Δsell) contracts and VND over the 60 s bars of one futures code."""
    net_c = 0.0
    net_v = 0.0
    saw_c = False
    saw_v = False
    for b in bars:
        if b.symbol != symbol or b.bar_sec != CONTEXT_BAR_SEC:
            continue
        if b.f_buy_vol is not None or b.f_sell_vol is not None:
            net_c += float(b.f_buy_vol or 0) - float(b.f_sell_vol or 0)
            saw_c = True
        if b.f_buy_val is not None or b.f_sell_val is not None:
            net_v += float(b.f_buy_val or 0.0) - float(b.f_sell_val or 0.0)
            saw_v = True
    return (net_c if saw_c else None, net_v if saw_v else None)


class FuturesContextSeries:
    """Front-month foreign net as of any bar end (FORMULAS §A10, foreign-flow-v6)."""

    def __init__(self, symbol: str | None, bars: Sequence[BarRow]) -> None:
        self.symbol = symbol
        self._bars = sorted(
            (b for b in bars if b.symbol == symbol and b.bar_sec == CONTEXT_BAR_SEC),
            key=lambda b: b.bar_end,
        )
        self._ends = [b.bar_end for b in self._bars]
        self._cache: dict[datetime, FuturesContext] = {}

    def at(self, bar_end: datetime) -> FuturesContext:
        """Net from open to ``bar_end``: only bars ending at or before it."""
        if self.symbol is None:
            return FuturesContext()
        found = self._cache.get(bar_end)
        if found is None:
            seen = self._bars[: bisect_right(self._ends, bar_end)]
            net_c, net_v = net_over_bars(seen, symbol=self.symbol)
            found = FuturesContext(
                symbol=self.symbol, net_contracts=net_c, net_vnd=net_v, note="context_only"
            )
            self._cache[bar_end] = found
        return found


def build_futures_context(
    *,
    session_date: date,
    bronze_root: Path,
    universe_futures: list[str],
    bars: Sequence[BarRow],
) -> FuturesContextSeries:
    """Front-month series for the session. The contract choice uses ``lastTradingDate``
    (fixed calendar data), not intraday values."""
    rows = latest_futures_detail_rows(bronze_root, session_date.isoformat())
    front = resolve_front_month(
        session_date=session_date,
        universe_futures=universe_futures,
        detail_rows=rows,
    )
    return FuturesContextSeries(front, bars)
