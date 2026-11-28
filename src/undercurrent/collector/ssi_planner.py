"""Window planner: ≤30 calendar-day chunks, gaps + 7-session overlap."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from undercurrent.collector.ssi_manifest import CoverageManifest, DateRange

MAX_WINDOW_DAYS = 30
OVERLAP_SESSIONS = 7


class WindowReason(StrEnum):
    INITIAL = "initial"
    GAP = "gap"
    OVERLAP = "overlap"
    FULL_HISTORY = "full_history"


@dataclass(frozen=True)
class FetchWindow:
    symbol: str
    kind: str  # equity | index
    start: date
    end: date
    reason: WindowReason


def plan_windows(
    *,
    symbol: str,
    kind: str,
    target_start: date,
    target_end: date,
    manifest: CoverageManifest | None = None,
    overlap_sessions: int = OVERLAP_SESSIONS,
) -> list[FetchWindow]:
    """Plan ≤30d windows covering [target_start, target_end].

    Empty manifest → initial cover of full range.
    With coverage → gaps + overlap_sessions calendar days at covered edges
    (approximation of trading sessions for planner; report uses calendar).
    """
    if target_end < target_start:
        return []
    covered = manifest.covered_ranges(symbol) if manifest else []
    if not covered:
        return _chunk(symbol, kind, target_start, target_end, WindowReason.INITIAL)

    # Build uncovered segments within target
    gaps = _gaps(target_start, target_end, covered)
    windows: list[FetchWindow] = []
    for g in gaps:
        windows.extend(_chunk(symbol, kind, g.start, g.end, WindowReason.GAP))

    # Overlap at each covered edge inside target
    overlap_days = max(1, overlap_sessions)  # treat sessions ≈ days for windowing
    for c in covered:
        # trailing edge of covered range (re-fetch last N days)
        ov_end = min(c.end, target_end)
        ov_start = max(target_start, ov_end - timedelta(days=overlap_days - 1))
        if ov_start <= ov_end:
            windows.extend(_chunk(symbol, kind, ov_start, ov_end, WindowReason.OVERLAP))
        # leading edge
        ov_start2 = max(c.start, target_start)
        ov_end2 = min(target_end, ov_start2 + timedelta(days=overlap_days - 1))
        if ov_start2 <= ov_end2 and DateRange(ov_start2, ov_end2) != DateRange(ov_start, ov_end):
            windows.extend(
                _chunk(symbol, kind, ov_start2, ov_end2, WindowReason.OVERLAP)
            )

    return _dedupe_windows(windows)


def full_history_windows(*, symbol: str, start: date, end: date) -> list[FetchWindow]:
    """≤30d windows over [start, end] for one equity, ignoring manifest coverage."""
    return _chunk(symbol, "equity", start, end, WindowReason.FULL_HISTORY)


def _chunk(
    symbol: str, kind: str, start: date, end: date, reason: WindowReason
) -> list[FetchWindow]:
    out: list[FetchWindow] = []
    cur = start
    while cur <= end:
        chunk_end = min(end, cur + timedelta(days=MAX_WINDOW_DAYS - 1))
        out.append(
            FetchWindow(symbol=symbol, kind=kind, start=cur, end=chunk_end, reason=reason)
        )
        cur = chunk_end + timedelta(days=1)
    return out


def _gaps(target_start: date, target_end: date, covered: list[DateRange]) -> list[DateRange]:
    gaps: list[DateRange] = []
    cursor = target_start
    for c in sorted(covered, key=lambda r: r.start):
        if c.end < target_start or c.start > target_end:
            continue
        cs = max(c.start, target_start)
        ce = min(c.end, target_end)
        if cursor < cs:
            gaps.append(DateRange(cursor, cs - timedelta(days=1)))
        cursor = max(cursor, ce + timedelta(days=1))
    if cursor <= target_end:
        gaps.append(DateRange(cursor, target_end))
    return gaps


def _dedupe_windows(windows: list[FetchWindow]) -> list[FetchWindow]:
    seen: set[tuple[str, date, date, str]] = set()
    out: list[FetchWindow] = []
    for w in sorted(windows, key=lambda x: (x.symbol, x.start, x.end, x.reason.value)):
        key = (w.symbol, w.start, w.end, w.kind)
        if key in seen:
            continue
        seen.add(key)
        out.append(w)
    return out
