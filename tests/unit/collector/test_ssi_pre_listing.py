from __future__ import annotations

from datetime import date

from undercurrent.collector.ssi_report import render_report, split_missing_pre_listing


def test_split_pre_listing_before_first_session() -> None:
    cal = [date(2026, 1, 2), date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)]
    have = {date(2026, 1, 6), date(2026, 1, 7)}
    missing, pre = split_missing_pre_listing(cal, have)
    assert pre == [date(2026, 1, 2), date(2026, 1, 5)]
    assert missing == []


def test_split_missing_after_first_session() -> None:
    cal = [date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)]
    have = {date(2026, 1, 5), date(2026, 1, 7)}
    missing, pre = split_missing_pre_listing(cal, have)
    assert pre == []
    assert missing == [date(2026, 1, 6)]


def test_render_pre_listing_section() -> None:
    body = render_report(
        run_date=date(2026, 1, 10),
        universe_origins={"NEW": {"SSI"}},
        neo_message=None,
        diffs={},
        sessions_per_symbol={"NEW": 2},
        missing={"NEW": [date(2026, 1, 9)]},
        overlaps=[],
        jumps=[],
        suspicious=[],
        failures=[],
        run_symbols=["NEW"],
        pre_listing={"NEW": [date(2026, 1, 2), date(2026, 1, 5)]},
    )
    assert "## PRE_LISTING" in body
    assert "2026-01-02" in body
    assert "NEW: 2026-01-09" in body  # still under Missing
