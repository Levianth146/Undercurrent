"""Fake-clock unit tests for stream_stale_sec watchdog (CONT / BREAK / holiday)."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from undercurrent.collector.stream_stale import stream_stale
from undercurrent.common.clock import HCM


def test_stream_stale_on_cont_after_threshold() -> None:
    now = datetime(2026, 11, 17, 10, 5, tzinfo=HCM)  # Monday CONT
    last = now - timedelta(seconds=45)
    assert stream_stale(
        now=now,
        last_recv_ts=last,
        phase="CONT_AM",
        stream_stale_sec=30,
    )


def test_stream_stale_silent_on_break() -> None:
    now = datetime(2026, 11, 17, 12, 0, tzinfo=HCM)
    last = now - timedelta(seconds=120)
    assert not stream_stale(
        now=now,
        last_recv_ts=last,
        phase="BREAK",
        stream_stale_sec=30,
    )


def test_stream_stale_silent_on_holiday() -> None:
    now = datetime(2026, 11, 24, 10, 0, tzinfo=HCM)  # Văn hóa VN holiday
    last = now - timedelta(seconds=120)
    assert not stream_stale(
        now=now,
        last_recv_ts=last,
        phase="CONT_AM",
        session_date=date(2026, 11, 24),
        stream_stale_sec=30,
        config={"holidays": ["2026-11-24"]},
    )


def test_stream_stale_silent_within_threshold() -> None:
    now = datetime(2026, 11, 17, 10, 5, tzinfo=HCM)
    last = now - timedelta(seconds=10)
    assert not stream_stale(
        now=now,
        last_recv_ts=last,
        phase="CONT_AM",
        stream_stale_sec=30,
    )
