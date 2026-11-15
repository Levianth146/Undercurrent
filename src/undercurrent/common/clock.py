"""Timezone helpers — session_date in Asia/Ho_Chi_Minh."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def now_hcm() -> datetime:
    """Wall clock for LIVE collector receive timestamps only."""
    return datetime.now(tz=HCM)


def session_date_of(ts: datetime) -> date:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=HCM)
    return ts.astimezone(HCM).date()
