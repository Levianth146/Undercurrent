from datetime import datetime, timedelta

from undercurrent.collector.coverage import CoverageTracker
from undercurrent.common.clock import HCM


def test_futures_silent_triggers_flag() -> None:
    tr = CoverageTracker(window_sec=60)
    tr.expected_futures_keys = {"41I1GB000", "41I1GC000"}
    now = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    tr.reset_window(now)
    later = now + timedelta(seconds=61)
    assert tr.futures_silent(later, cont=True) is True
    tr.note_key("41I1GB000", is_future=True)
    # still missing one but seen set non-empty — silent means NO futures seen
    tr2 = CoverageTracker(window_sec=60)
    tr2.expected_futures_keys = {"41I1GB000"}
    tr2.reset_window(now)
    tr2.note_key("41I1GB000", is_future=True)
    assert tr2.futures_silent(later, cont=True) is False
