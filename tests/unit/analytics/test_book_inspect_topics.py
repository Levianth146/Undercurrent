"""book_inspect accepts stockInfo + legacy type-2 bronze topics (both session days)."""

from __future__ import annotations

from pathlib import Path

import pytest

from undercurrent.analytics.book_inspect import _load_event_and_snaps, inspect_event
from undercurrent.providers.neo.topics import stock_info_bronze_topics

BRONZE = Path("bronze")
REPORTS = Path("reports/book")


@pytest.mark.parametrize(
    ("session_date", "event_id"),
    [
        ("2026-11-16", 2464),  # legacy bronze topic type-2
        ("2026-11-17", 3748),  # canonical bronze topic stockInfo
    ],
)
def test_book_inspect_nonempty_on_both_topic_eras(
    session_date: str, event_id: int
) -> None:
    if not (BRONZE / session_date).is_dir():
        pytest.skip(f"bronze/{session_date} not present")
    if not (REPORTS / f"{session_date}.json").is_file():
        pytest.skip(f"reports/book/{session_date}.json not present")

    topics = stock_info_bronze_topics()
    assert "stockInfo" in topics and "type-2" in topics

    event, snaps, src = _load_event_and_snaps(
        session_date,
        event_id,
        bronze_root=BRONZE,
        report_dir=REPORTS,
        pad_sec=5.0,
    )
    if event is None:
        pytest.skip(
            f"event {event_id} missing for {session_date} "
            "(report/DB has no pulls — regenerate book report)"
        )
    assert snaps, f"empty snapshot table for {session_date} event {event_id} (src={src})"
    md = inspect_event(event=event, snapshots=snaps, pad_sec=5.0)
    assert "| time_hcm |" in md
    # At least one data row beyond the header separator
    data_rows = [
        ln
        for ln in md.splitlines()
        if ln.startswith("|") and "time_hcm" not in ln and "---" not in ln
    ]
    assert data_rows, md
