"""Bar slot quality flags — no_trade, NO_DATA, FEED_GAP, PARTIAL (F003 / FORMULAS §0.4)."""

from __future__ import annotations

from datetime import datetime


def slot_quality_flags(
    *,
    ever_seen: bool,
    had_trade: bool,
    feed_gap: bool,
    partial: bool = False,
) -> list[str]:
    if feed_gap:
        flags = ["FEED_GAP"]
    elif not ever_seen:
        flags = ["NO_DATA"]
    elif not had_trade:
        flags = ["no_trade"]
    else:
        flags = []
    # PARTIAL: bar window extends past last event (end of data / feed stop)
    if partial and "PARTIAL" not in flags:
        flags = [*flags, "PARTIAL"]
    return flags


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
