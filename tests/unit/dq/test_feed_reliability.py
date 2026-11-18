"""Feed reliability helpers for DQ report."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from undercurrent.dq.report import _in_cont

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_in_cont_windows() -> None:
    assert _in_cont(datetime(2026, 11, 18, 10, 0, tzinfo=HCM)) is True
    assert _in_cont(datetime(2026, 11, 18, 13, 30, tzinfo=HCM)) is True
    assert _in_cont(datetime(2026, 11, 18, 12, 0, tzinfo=HCM)) is False  # lunch
    assert _in_cont(datetime(2026, 11, 18, 8, 0, tzinfo=HCM)) is False
