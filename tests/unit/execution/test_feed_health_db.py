"""DB feed health must not require bronze (shape smoke with empty/mocked rows)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from undercurrent.execution.book_freshness import SessionFeedSnapshot, load_session_feed_from_db

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


class _FakeResult:
    def __init__(self, value):
        self._value = value

    def scalar(self):
        return self._value

    def mappings(self):
        if isinstance(self._value, list):
            return self._value
        return []

    def first(self):
        return None


class _FakeConn:
    def __init__(self):
        self.calls = 0

    def execute(self, _sql, _params=None):
        self.calls += 1
        # MAX(recv_ts) / GROUP BY / percentile / conn_event / dq
        if self.calls == 1:
            return _FakeResult(datetime(2026, 11, 16, 13, 4, 3, tzinfo=HCM))
        if self.calls == 2:
            return _FakeResult(
                [{"symbol": "VIC", "last_recv": datetime(2026, 11, 16, 13, 4, 3, tzinfo=HCM)}]
            )
        if self.calls == 3:
            return _FakeResult(1.5)  # p99
        return _FakeResult([])


def test_load_session_feed_from_db_builds_snapshot() -> None:
    conn = _FakeConn()
    snap = load_session_feed_from_db(
        conn,
        "2026-11-16",
        datetime(2026, 11, 16, 13, 4, 3, 386000, tzinfo=HCM),
        ["VIC"],
    )
    assert isinstance(snap, SessionFeedSnapshot)
    assert snap.feed_last_recv is not None
    assert "VIC" in snap.last_recv_by_symbol
    h = snap.health_for("VIC")
    assert h.book_age_s is not None
    assert h.p99_gap_s == 1.5
