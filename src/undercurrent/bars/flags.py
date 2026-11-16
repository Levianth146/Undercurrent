"""Bar slot quality flags — no_trade, NO_DATA, FEED_GAP (F003 / FORMULAS §0.4)."""

from __future__ import annotations

from datetime import datetime


def slot_quality_flags(
    *,
    ever_seen: bool,
    had_trade: bool,
    feed_gap: bool,
) -> list[str]:
    if feed_gap:
        return ["FEED_GAP"]
    if not ever_seen:
        return ["NO_DATA"]
    if not had_trade:
        return ["no_trade"]
    return []


def is_feed_gap_silence(
    *,
    last_any_symbol_ts: datetime | None,
    bar_end: datetime,
    feed_gap_sec: int,
) -> bool:
    """True if no accepted stockInfo for any universe symbol for feed_gap_sec ending in slot."""
    if last_any_symbol_ts is None:
        return False
    gap = (bar_end - last_any_symbol_ts).total_seconds()
    return gap >= float(feed_gap_sec)
