"""Session-aware NEO token refresh: never refresh inside VN trading windows."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from undercurrent.common.clock import HCM
from undercurrent.providers.neo.auth import ProviderSession
from undercurrent.providers.neo.token_schedule import (
    schedule_token_refresh,
)


def _dt(d: date, hour: int, minute: int, second: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, hour, minute, second, tzinfo=HCM)


def test_refresh_pulled_before_ato_window() -> None:
    """Natural refresh inside morning protected (ATO/CONT_AM) → 08:45 pre_session."""
    # Wed 2026-11-18 — trading day
    d = date(2026, 11, 18)
    lead = timedelta(minutes=15)
    # refresh at 09:05 (= exp − 15m) falls in 08:55–11:35
    natural = _dt(d, 9, 5)
    expires_at = natural + lead
    when, reason = schedule_token_refresh(expires_at, lead)
    assert when == _dt(d, 8, 45)
    assert reason == "pre_session"

    sess = ProviderSession(
        access_token="t",
        expires_at=expires_at,
        refresh_lead=lead,
        device_id="dev",
    )
    assert sess.should_refresh_at(_dt(d, 8, 44, 59)) is False
    assert sess.should_refresh_at(_dt(d, 8, 45)) is True


def test_refresh_pulled_before_atc_window() -> None:
    """Natural refresh inside afternoon protected (ATC margin) → 12:45 margin."""
    d = date(2026, 11, 18)
    lead = timedelta(minutes=15)
    natural = _dt(d, 14, 30)  # ATC / CONT_PM
    expires_at = natural + lead
    when, reason = schedule_token_refresh(expires_at, lead)
    assert when == _dt(d, 12, 45)
    assert reason == "margin"

    sess = ProviderSession(
        access_token="t",
        expires_at=expires_at,
        refresh_lead=lead,
        device_id="dev",
    )
    assert sess.should_refresh_at(_dt(d, 12, 44)) is False
    assert sess.should_refresh_at(_dt(d, 12, 45)) is True


def test_refresh_during_lunch_allowed() -> None:
    """11:35–12:55 is not protected — natural refresh stands."""
    d = date(2026, 11, 18)
    lead = timedelta(minutes=15)
    natural = _dt(d, 12, 10)
    expires_at = natural + lead
    when, reason = schedule_token_refresh(expires_at, lead)
    assert when == natural
    assert reason is None

    sess = ProviderSession(
        access_token="t",
        expires_at=expires_at,
        refresh_lead=lead,
        device_id="dev",
    )
    assert sess.should_refresh_at(_dt(d, 12, 9, 59)) is False
    assert sess.should_refresh_at(natural) is True


def test_weekend_refresh_not_pulled() -> None:
    """Weekend: protected windows do not apply."""
    d = date(2026, 11, 21)  # Saturday
    assert d.weekday() == 5
    lead = timedelta(minutes=15)
    natural = _dt(d, 9, 5)  # would be morning-protected on a weekday
    expires_at = natural + lead
    when, reason = schedule_token_refresh(expires_at, lead)
    assert when == natural
    assert reason is None

    sess = ProviderSession(
        access_token="t",
        expires_at=expires_at,
        refresh_lead=lead,
        device_id="dev",
    )
    assert sess.should_refresh_at(_dt(d, 8, 45)) is False
    assert sess.should_refresh_at(natural) is True
