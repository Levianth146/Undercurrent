"""Timezone helpers and event-time clock — session_date in Asia/Ho_Chi_Minh."""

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


class EventClock:
    """Event-time clock for engine/bar math (constitution IV / F003).

    Advances only via :meth:`advance` with timestamps from the Source stream.
    Must never read wall clock for metric logic.
    """

    def __init__(self) -> None:
        self._now: datetime | None = None

    @property
    def now(self) -> datetime | None:
        return self._now

    def advance(self, ts: datetime) -> None:
        if ts.tzinfo is None:
            msg = "EventClock requires timezone-aware timestamps"
            raise ValueError(msg)
        if self._now is not None and ts < self._now:
            msg = f"EventClock regress: {ts!r} < {self._now!r}"
            raise ValueError(msg)
        self._now = ts
