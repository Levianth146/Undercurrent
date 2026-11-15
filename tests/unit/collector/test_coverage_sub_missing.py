from datetime import datetime, timedelta

from undercurrent.collector.coverage import CoverageTracker
from undercurrent.common.clock import HCM


def test_sub_missing_after_window() -> None:
    tr = CoverageTracker(window_sec=60)
    tr.expected_equity_keys = {"HPG", "VPB", "FPT"}
    now = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    tr.reset_window(now)
    tr.note_key("HPG")
    tr.note_key("VPB")
    later = now + timedelta(seconds=61)
    missing = tr.missing_equities(later, cont=True)
    assert missing == ["FPT"]
    first = tr.should_resend_batch(missing)
    assert first == ["FPT"]
    second = tr.should_resend_batch(missing)
    assert second == []  # one-shot


def test_no_check_outside_cont() -> None:
    tr = CoverageTracker()
    tr.expected_equity_keys = {"HPG"}
    now = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    tr.reset_window(now)
    later = now + timedelta(seconds=120)
    assert tr.missing_equities(later, cont=False) == []
