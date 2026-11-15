from __future__ import annotations

from datetime import date, timedelta

from undercurrent.collector.ssi_manifest import CoverageManifest
from undercurrent.collector.ssi_planner import MAX_WINDOW_DAYS, WindowReason, plan_windows


def test_empty_manifest_chunks_max_30() -> None:
    start = date(2026, 1, 1)
    end = start + timedelta(days=399)
    windows = plan_windows(
        symbol="AAA", kind="equity", target_start=start, target_end=end, manifest=None
    )
    assert windows
    assert all(w.reason == WindowReason.INITIAL for w in windows)
    for w in windows:
        assert (w.end - w.start).days + 1 <= MAX_WINDOW_DAYS
    # contiguous cover
    assert windows[0].start == start
    assert windows[-1].end == end
    for i in range(len(windows) - 1):
        assert windows[i].end + timedelta(days=1) == windows[i + 1].start


def test_overlap_after_coverage() -> None:
    m = CoverageManifest()
    m.add_coverage("AAA", date(2026, 1, 1), date(2026, 6, 30))
    windows = plan_windows(
        symbol="AAA",
        kind="equity",
        target_start=date(2026, 1, 1),
        target_end=date(2026, 6, 30),
        manifest=m,
    )
    assert windows
    assert all(w.reason == WindowReason.OVERLAP for w in windows)
