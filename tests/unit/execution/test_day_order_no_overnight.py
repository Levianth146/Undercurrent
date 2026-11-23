"""Day orders must not carry overnight; GTC may."""

from __future__ import annotations

from datetime import UTC, date, datetime

from undercurrent.execution.replay_semantics import (
    order_is_gtc,
    should_carry_overnight,
)


def test_default_pretrade_is_not_gtc() -> None:
    assert order_is_gtc({"pretrade": {}}) is False
    assert order_is_gtc({"pretrade": {"gtc": False}}) is False


def test_gtc_flag_and_tif() -> None:
    assert order_is_gtc({"pretrade": {"gtc": True}}) is True
    assert order_is_gtc({"pretrade": {"time_in_force": "GTC"}}) is True
    assert order_is_gtc({"pretrade": {"tif": "gtc"}}) is True


def test_day_order_does_not_carry_overnight() -> None:
    row = {
        "decision_ts": datetime(2026, 11, 16, 3, 0, tzinfo=UTC),
        "arrival_ts": datetime(2026, 11, 16, 3, 0, tzinfo=UTC),
        "pretrade": {},
        "status": "WORKING",
    }
    assert should_carry_overnight(row, session_date=date(2026, 11, 17)) is False
    assert should_carry_overnight(row, session_date=date(2026, 11, 16)) is True


def test_gtc_may_carry_overnight() -> None:
    row = {
        "decision_ts": datetime(2026, 11, 16, 3, 0, tzinfo=UTC),
        "arrival_ts": datetime(2026, 11, 16, 3, 0, tzinfo=UTC),
        "pretrade": {"gtc": True},
        "status": "WORKING",
    }
    assert should_carry_overnight(row, session_date=date(2026, 11, 17)) is True
