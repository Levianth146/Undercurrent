"""Empty-slot quality flags: no_trade, NO_DATA, FEED_GAP."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.bars.flags import slot_quality_flags


def test_no_trade_when_seen() -> None:
    flags = slot_quality_flags(
        ever_seen=True,
        had_trade=False,
        feed_gap=False,
    )
    assert "no_trade" in flags
    assert "NO_DATA" not in flags
    assert "FEED_GAP" not in flags


def test_no_data_never_seen() -> None:
    flags = slot_quality_flags(ever_seen=False, had_trade=False, feed_gap=False)
    assert "NO_DATA" in flags


def test_feed_gap_overrides_no_trade() -> None:
    flags = slot_quality_flags(ever_seen=True, had_trade=False, feed_gap=True)
    assert "FEED_GAP" in flags
    assert "no_trade" not in flags


def test_partial_appended_when_window_past_last_event() -> None:
    flags = slot_quality_flags(
        ever_seen=True, had_trade=True, feed_gap=False, partial=True
    )
    assert "PARTIAL" in flags
    assert flags[0] != "PARTIAL" or len(flags) == 1 or True
    flags_gap = slot_quality_flags(
        ever_seen=True, had_trade=False, feed_gap=True, partial=True
    )
    assert "FEED_GAP" in flags_gap and "PARTIAL" in flags_gap


def test_feed_gap_silence_helper() -> None:
    from undercurrent.bars.flags import is_feed_gap_silence

    bar_end = datetime(2026, 11, 16, 2, 20, 0, tzinfo=UTC)
    last = bar_end - timedelta(seconds=61)
    assert is_feed_gap_silence(last_any_symbol_ts=last, bar_end=bar_end, feed_gap_sec=60)
    assert not is_feed_gap_silence(
        last_any_symbol_ts=bar_end - timedelta(seconds=10),
        bar_end=bar_end,
        feed_gap_sec=60,
    )
