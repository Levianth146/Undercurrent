"""Resolve VN30 equities and front/next futures from NEO REST payloads."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any


@dataclass
class FutureContract:
    code: str
    last_trading_date: date


@dataclass
class WatchedUniverse:
    equities: list[str] = field(default_factory=list)
    indices: list[str] = field(default_factory=lambda: ["VNINDEX", "VN30"])
    session_markets: list[str] = field(default_factory=lambda: ["HOSE", "HNX", "FU"])
    futures: list[FutureContract] = field(default_factory=list)
    resolved_at: datetime | None = None

    @property
    def futures_codes(self) -> list[str]:
        return [f.code for f in self.futures]


def _parse_dd_mm_yyyy(s: str) -> date:
    # NEO uses dd/MM/yyyy
    d, m, y = s.split("/")
    return date(int(y), int(m), int(d))


def equities_from_stock_detail_by_index(payload: dict[str, Any]) -> list[str]:
    data = payload.get("data") or {}
    content = data.get("content") if isinstance(data, dict) else data
    if not isinstance(content, list):
        return []
    out: list[str] = []
    for row in content:
        sym = row.get("symbol") or row.get("stockId")
        if sym:
            out.append(str(sym))
    return out


def pick_front_next_futures(
    payload: dict[str, Any], *, today: date
) -> list[FutureContract]:
    """Front + next by ascending lastTradingDate >= today. Opaque KRX codes."""
    data = payload.get("data") or {}
    content = data.get("content") if isinstance(data, dict) else data
    if not isinstance(content, list):
        return []
    rows: list[FutureContract] = []
    for row in content:
        code = str(row.get("symbol") or row.get("stockId") or "")
        ltd_raw = row.get("lastTradingDate")
        if not code or not ltd_raw:
            continue
        ltd = _parse_dd_mm_yyyy(str(ltd_raw))
        if ltd >= today:
            rows.append(FutureContract(code=code, last_trading_date=ltd))
    rows.sort(key=lambda c: (c.last_trading_date, c.code))
    return rows[:2]


def diff_universe(old: WatchedUniverse, new: WatchedUniverse) -> dict[str, list[str]]:
    old_eq, new_eq = set(old.equities), set(new.equities)
    old_fu, new_fu = set(old.futures_codes), set(new.futures_codes)
    return {
        "equities_added": sorted(new_eq - old_eq),
        "equities_removed": sorted(old_eq - new_eq),
        "futures_added": sorted(new_fu - old_fu),
        "futures_removed": sorted(old_fu - new_fu),
    }


def full_universe_detail(universe: WatchedUniverse) -> dict[str, Any]:
    """Payload detail for `_conn` event=universe (F001 → F003/F013)."""
    return {
        "equities": list(universe.equities),
        "futures": list(universe.futures_codes),
        "indices": list(universe.indices),
        "source": "NEO",
    }
