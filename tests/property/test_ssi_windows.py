from __future__ import annotations

from datetime import date, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from undercurrent.collector.ssi_planner import MAX_WINDOW_DAYS, plan_windows


@given(st.integers(min_value=1, max_value=400))
@settings(max_examples=30)
def test_windows_cover_range_without_holes(n_days: int) -> None:
    start = date(2026, 1, 1)
    end = start + timedelta(days=n_days - 1)
    windows = plan_windows(
        symbol="X", kind="equity", target_start=start, target_end=end, manifest=None
    )
    covered: set[date] = set()
    for w in windows:
        assert (w.end - w.start).days + 1 <= MAX_WINDOW_DAYS
        cur = w.start
        while cur <= w.end:
            covered.add(cur)
            cur += timedelta(days=1)
    expected = {start + timedelta(days=i) for i in range(n_days)}
    assert covered == expected
