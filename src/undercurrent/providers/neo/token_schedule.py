"""Session-aware NEO token refresh — never refresh inside VN trading windows."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from undercurrent.common.clock import HCM
from undercurrent.market_rules.rules import is_trading_day

# Protected windows (Asia/Ho_Chi_Minh) on trading days — half-open [start, end).
_PROTECTED: tuple[tuple[time, time, time, str], ...] = (
    # (window_start, window_end, latest_safe_before, reason)
    (time(8, 55), time(11, 35), time(8, 45), "pre_session"),
    (time(12, 55), time(15, 5), time(12, 45), "margin"),
)

TradingDayFn = Callable[[date], bool]


@dataclass(frozen=True)
class RefreshSchedule:
    """When the collector should re-login, and why if pulled early."""

    at: datetime
    reason: str | None  # None = natural (exp − lead); else pre_session | margin
    natural_at: datetime


def _as_hcm(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=HCM)
    return dt.astimezone(HCM)


def schedule_token_refresh(
    expires_at: datetime,
    refresh_lead: timedelta,
    *,
    is_trading_day_fn: TradingDayFn | None = None,
) -> tuple[datetime, str | None]:
    """Return ``(refresh_at, reason)``.

    Natural time is ``expires_at − refresh_lead``. On a trading day, if that falls
    inside a protected window, pull forward to the latest safe point before the
    window (08:45 / 12:45). Lunch (11:35–12:55) and weekends are allowed.
    """
    sched = plan_token_refresh(
        expires_at, refresh_lead, is_trading_day_fn=is_trading_day_fn
    )
    return sched.at, sched.reason


def plan_token_refresh(
    expires_at: datetime,
    refresh_lead: timedelta,
    *,
    is_trading_day_fn: TradingDayFn | None = None,
) -> RefreshSchedule:
    exp = _as_hcm(expires_at)
    natural = exp - refresh_lead
    day_fn = is_trading_day_fn or (lambda d: is_trading_day(d))
    if not day_fn(natural.date()):
        return RefreshSchedule(at=natural, reason=None, natural_at=natural)

    t = natural.timetz().replace(tzinfo=None)
    for start, end, safe, reason in _PROTECTED:
        if start <= t < end:
            pulled = natural.replace(
                hour=safe.hour, minute=safe.minute, second=0, microsecond=0
            )
            return RefreshSchedule(at=pulled, reason=reason, natural_at=natural)
    return RefreshSchedule(at=natural, reason=None, natural_at=natural)
