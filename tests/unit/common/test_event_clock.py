"""EventClock advances only from supplied event timestamps."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from undercurrent.common.clock import EventClock


def test_event_clock_starts_unset() -> None:
    clock = EventClock()
    assert clock.now is None


def test_event_clock_advances_from_event_ts() -> None:
    clock = EventClock()
    t0 = datetime(2026, 11, 16, 2, 15, 0, tzinfo=UTC)
    t1 = t0 + timedelta(seconds=15)
    clock.advance(t0)
    assert clock.now == t0
    clock.advance(t1)
    assert clock.now == t1


def test_event_clock_rejects_regress() -> None:
    clock = EventClock()
    t0 = datetime(2026, 11, 16, 2, 15, 0, tzinfo=UTC)
    clock.advance(t0)
    with pytest.raises(ValueError):
        clock.advance(t0 - timedelta(seconds=1))


def test_event_clock_does_not_call_now_hcm(monkeypatch: pytest.MonkeyPatch) -> None:
    """Guard: EventClock.advance must not call wall clock helper."""
    import undercurrent.common.clock as clock_mod

    def boom(*_a: object, **_k: object) -> datetime:
        raise AssertionError("wall clock must not be read")

    monkeypatch.setattr(clock_mod, "now_hcm", boom)
    clock = EventClock()
    clock.advance(datetime(2026, 11, 16, 2, 0, 0, tzinfo=UTC))
    assert clock.now is not None
