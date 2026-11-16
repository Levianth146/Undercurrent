"""CONT bar grid + universe helpers (Asia/Ho_Chi_Minh). FORMULAS §0.4."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.store.bronze_reader import iter_conn_records

HCM = ZoneInfo("Asia/Ho_Chi_Minh")

# HOSE CONT windows (local) — configs/market_rules.yaml continuous_phases
_HOSE_CONT = (
    (9, 15, 0, 11, 30, 0),  # CONT_AM start h,m,s end h,m,s (end exclusive for last bar)
    (13, 0, 0, 14, 30, 0),  # CONT_PM
)
_FU_CONT = (
    (9, 0, 0, 11, 30, 0),
    (13, 0, 0, 14, 30, 0),
)

# AM CONT minutes for HOSE = 135 → slots 0..134; PM starts at 135
_HOSE_AM_MINUTES = 135


def _cont_windows(market: str) -> tuple[tuple[int, int, int, int, int, int], ...]:
    if market.upper() in {"FU", "FUTURE", "FUTURES"}:
        return _FU_CONT
    return _HOSE_CONT


def cont_bar_ends(session_date: date, *, bar_sec: int, market: str = "HOSE") -> list[datetime]:
    """Enumerate CONT bar end timestamps (exclusive-open, inclusive-end grid)."""
    if bar_sec not in {15, 60}:
        msg = f"unsupported bar_sec={bar_sec}"
        raise ValueError(msg)
    out: list[datetime] = []
    for sh, sm, ss, eh, em, es in _cont_windows(market):
        start = datetime(
            session_date.year,
            session_date.month,
            session_date.day,
            sh,
            sm,
            ss,
            tzinfo=HCM,
        )
        end = datetime(
            session_date.year,
            session_date.month,
            session_date.day,
            eh,
            em,
            es,
            tzinfo=HCM,
        )
        t = start + timedelta(seconds=bar_sec)
        while t <= end:
            out.append(t)
            t += timedelta(seconds=bar_sec)
    return out


def slot_of(ts: datetime, *, market: str = "HOSE") -> int:
    """FORMULAS §0.4 — minutes since CONT open (AM 0–134, PM 135+ for HOSE)."""
    local = ts.astimezone(HCM)
    if market.upper() in {"FU", "FUTURE", "FUTURES"}:
        am_open = local.replace(hour=9, minute=0, second=0, microsecond=0)
        pm_open = local.replace(hour=13, minute=0, second=0, microsecond=0)
        am_minutes = 150  # 09:00–11:30
    else:
        am_open = local.replace(hour=9, minute=15, second=0, microsecond=0)
        pm_open = local.replace(hour=13, minute=0, second=0, microsecond=0)
        am_minutes = _HOSE_AM_MINUTES
    if local < pm_open:
        mins = int((local - am_open).total_seconds() // 60)
        return max(0, mins)
    mins = int((local - pm_open).total_seconds() // 60)
    return am_minutes + max(0, mins)


def resolve_universe(
    *,
    conn_universe: list[str] | None,
    inferred_symbols: set[str],
    extra_equities: list[str],
) -> tuple[list[str], str]:
    """FR-005a — bronze _conn universe preferred; else inferred ∪ extra_equities."""
    if conn_universe:
        # preserve order, dedupe
        seen: set[str] = set()
        out: list[str] = []
        for s in conn_universe:
            if s not in seen:
                seen.add(s)
                out.append(s)
        return out, "CONN_UNIVERSE"
    merged = sorted(inferred_symbols | set(extra_equities))
    return merged, "INFERRED"


def read_conn_universe(
    bronze_root: Path, session_date: str
) -> dict[str, Any] | None:
    """Latest `_conn` event=universe with full lists for the session date."""
    latest: tuple[datetime, dict[str, Any]] | None = None
    for rec in iter_conn_records(bronze_root, session_date, provider="NEO"):
        payload = rec.payload
        if not isinstance(payload, dict):
            continue
        if payload.get("event") != "universe":
            continue
        detail = payload.get("detail")
        if not isinstance(detail, dict):
            continue
        eqs = detail.get("equities")
        if not isinstance(eqs, list) or not eqs:
            continue
        if latest is None or rec.recv_ts >= latest[0]:
            latest = (rec.recv_ts, detail)
    if latest is None:
        return None
    return latest[1]
