"""FORMULAS §C — STALE_BOOK_ASOF + book_age_s / p99 gap (NEO change-driven feed).

NEO stockInfo fires on change; illiquid names are silent 20–40 s with a healthy
feed. Quiet ≠ stale. Flag only on feed-wide failure or pathological silence.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.providers.neo.peek import STOCK_INFO, peek_frame
from undercurrent.providers.neo.topics import stock_info_bronze_topics
from undercurrent.store.bronze_reader import (
    _iter_file_records,
    iter_bronze_files,
    iter_conn_records,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
FEED_SILENT_SEC = 10.0
PATHOLOGICAL_AGE_SEC = 30 * 60.0  # 30 min during CONT


@dataclass(frozen=True, slots=True)
class FeedHealth:
    """Per-call inputs for STALE_BOOK_ASOF (FORMULAS §C)."""

    in_disconnect: bool = False
    feed_silent: bool = False
    book_age_s: float | None = None
    p99_gap_s: float | None = None


def is_stale_book_asof(*, phase: str, health: FeedHealth | None) -> bool:
    """STALE_BOOK_ASOF iff disconnect, feed-silent 10 s, or pathological 30 min."""
    if health is None:
        return False
    if health.in_disconnect or health.feed_silent:
        return True
    if phase.upper().startswith("CONT") and health.book_age_s is not None:
        if health.book_age_s > PATHOLOGICAL_AGE_SEC:
            return True
    return False


def _p99(gaps: list[float]) -> float | None:
    if not gaps:
        return None
    s = sorted(gaps)
    idx = min(len(s) - 1, max(0, int(round(0.99 * (len(s) - 1)))))
    return float(s[idx])


def disconnect_intervals(
    bronze_root: Path,
    session_date: str,
) -> list[tuple[datetime, datetime | None]]:
    """``(disconnect_ts, connected_ts|None)`` from ``_conn`` events."""
    open_start: datetime | None = None
    out: list[tuple[datetime, datetime | None]] = []
    if not bronze_root.is_dir():
        return out
    for rec in iter_conn_records(bronze_root, session_date, provider="NEO"):
        payload = rec.payload if isinstance(rec.payload, dict) else {}
        ev = payload.get("event")
        rts = rec.recv_ts
        if rts.tzinfo is None:
            rts = rts.replace(tzinfo=HCM)
        if ev == "disconnect":
            open_start = rts
        elif ev == "connected" and open_start is not None:
            out.append((open_start, rts))
            open_start = None
    if open_start is not None:
        out.append((open_start, None))
    return out


def as_of_in_disconnect(
    as_of: datetime,
    intervals: list[tuple[datetime, datetime | None]],
) -> bool:
    for start, end in intervals:
        if start <= as_of and (end is None or as_of <= end):
            return True
    return False


def _stock_info_paths_upto(
    bronze_root: Path, session_date: str, as_of: datetime
) -> list[Path]:
    """Bronze files whose prefix is a stockInfo topic (canonical or legacy)."""
    local = as_of.astimezone(HCM) if as_of.tzinfo else as_of.replace(tzinfo=HCM)
    neo = bronze_root / session_date / "NEO"
    prefixes = sorted(stock_info_bronze_topics())
    paths: list[Path] = []
    if neo.is_dir():
        for hour in range(8, local.hour + 1):
            for pref in prefixes:
                p = neo / f"{pref}-{hour:02d}.jsonl.zst"
                if p.is_file():
                    paths.append(p)
    if paths:
        return paths
    return [
        p
        for p in iter_bronze_files(bronze_root, session_date, "NEO")
        if any(p.name.startswith(f"{pref}-") for pref in prefixes)
    ]


@dataclass(frozen=True, slots=True)
class SessionFeedSnapshot:
    """One bronze pass ≤ as_of: feed-wide last recv + per-symbol age/p99."""

    as_of: datetime
    feed_last_recv: datetime | None
    in_disconnect: bool
    last_recv_by_symbol: dict[str, datetime]
    p99_gap_by_symbol: dict[str, float]

    def feed_silent(self, window_s: float = FEED_SILENT_SEC) -> bool:
        if self.feed_last_recv is None:
            return True
        return (self.as_of - self.feed_last_recv).total_seconds() > window_s

    def health_for(self, symbol: str) -> FeedHealth:
        sym = symbol.upper()
        last = self.last_recv_by_symbol.get(sym)
        age = (self.as_of - last).total_seconds() if last is not None else None
        return FeedHealth(
            in_disconnect=self.in_disconnect,
            feed_silent=self.feed_silent(),
            book_age_s=age,
            p99_gap_s=self.p99_gap_by_symbol.get(sym),
        )


def load_session_feed_from_db(
    conn: Any,
    session_date: str,
    as_of: datetime,
    symbols: Iterable[str],
) -> SessionFeedSnapshot:
    """FORMULAS §C feed health from silver / ops (indexed as_of) — no bronze scan."""
    from undercurrent.store import repositories as repos

    raw = repos.feed_health_from_db(
        conn, session_date=session_date, as_of=as_of, symbols=list(symbols)
    )
    last: dict[str, datetime] = {}
    for sym, ts in (raw.get("last_recv_by_symbol") or {}).items():
        if isinstance(ts, datetime):
            last[str(sym).upper()] = ts
    p99 = {
        str(k).upper(): float(v)
        for k, v in (raw.get("p99_gap_by_symbol") or {}).items()
    }
    feed_last = raw.get("feed_last_recv")
    if feed_last is not None and not isinstance(feed_last, datetime):
        feed_last = None
    return SessionFeedSnapshot(
        as_of=as_of,
        feed_last_recv=feed_last,
        in_disconnect=bool(raw.get("in_disconnect")),
        last_recv_by_symbol=last,
        p99_gap_by_symbol=p99,
    )


def load_session_feed(
    bronze_root: Path,
    session_date: str,
    as_of: datetime,
    symbols: Iterable[str],
) -> SessionFeedSnapshot:
    """Scan bronze stockInfo ≤ as_of + _conn disconnect windows (offline fallback)."""
    want = {str(s).upper() for s in symbols}
    last: dict[str, datetime] = {}
    gaps: dict[str, list[float]] = {s: [] for s in want}
    feed_last: datetime | None = None
    intervals = disconnect_intervals(bronze_root, session_date)
    in_disc = as_of_in_disconnect(as_of, intervals)

    if bronze_root.is_dir():
        stock_topics = stock_info_bronze_topics()
        for path in _stock_info_paths_upto(bronze_root, session_date, as_of):
            for rec in _iter_file_records(path):
                if rec.topic not in stock_topics:
                    continue
                rts = rec.recv_ts
                if rts.tzinfo is None:
                    rts = rts.replace(tzinfo=HCM)
                if rts > as_of:
                    break
                peek = peek_frame(bytes(rec.payload))
                if peek.type_id != STOCK_INFO or not peek.key:
                    continue
                sym = peek.key.upper()
                if feed_last is None or rts > feed_last:
                    feed_last = rts
                if sym not in want:
                    continue
                prev = last.get(sym)
                if prev is not None:
                    gaps[sym].append((rts - prev).total_seconds())
                last[sym] = rts

    p99 = {s: p for s, g in gaps.items() if (p := _p99(g)) is not None}
    return SessionFeedSnapshot(
        as_of=as_of,
        feed_last_recv=feed_last,
        in_disconnect=in_disc,
        last_recv_by_symbol=last,
        p99_gap_by_symbol=p99,
    )


# Back-compat alias used by older CLI wiring
def last_recv_by_symbol(
    bronze_root: Path,
    session_date: str,
    as_of: datetime,
    symbols: Iterable[str],
) -> dict[str, datetime]:
    return load_session_feed(bronze_root, session_date, as_of, symbols).last_recv_by_symbol
