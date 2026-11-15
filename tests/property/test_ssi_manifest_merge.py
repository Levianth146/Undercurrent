from __future__ import annotations

from datetime import date, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from undercurrent.collector.ssi_manifest import DateRange, merge_ranges


@given(st.lists(st.integers(min_value=0, max_value=100), min_size=1, max_size=8))
@settings(max_examples=40)
def test_merged_ranges_non_overlapping(offsets: list[int]) -> None:
    base = date(2026, 1, 1)
    ranges = [
        DateRange(base + timedelta(days=o), base + timedelta(days=o + 5)) for o in offsets
    ]
    merged = merge_ranges(ranges)
    for i in range(len(merged) - 1):
        assert merged[i].end < merged[i + 1].start
