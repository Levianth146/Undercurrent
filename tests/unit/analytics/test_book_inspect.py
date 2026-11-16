"""book_inspect window rendering smoke."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.analytics.book_inspect import inspect_event, render_snapshot_table


def test_inspect_event_window_table() -> None:
    t0 = datetime(2026, 11, 16, 3, 0, 0, tzinfo=UTC)
    t1 = t0 + timedelta(seconds=2)
    event = {
        "event_id": 1,
        "details": {"t0": t0.isoformat(), "t1": t1.isoformat()},
        "ts": t1,
    }
    snaps = [
        {
            "ts": t0 - timedelta(seconds=1),
            "bid_px_1": 100,
            "bid_qty_1": 10,
            "ask_px_1": 101,
            "ask_qty_1": 12,
            "cum_vol": 1000,
            "last_px": 100.5,
            "bronze_ref": "f:1",
        },
        {
            "ts": t0 + timedelta(seconds=1),
            "bid_px_1": 100,
            "bid_qty_1": 2,
            "ask_px_1": 101,
            "ask_qty_1": 12,
            "cum_vol": 1000,
            "last_px": 100.5,
            "bronze_ref": "f:2",
        },
    ]
    md = inspect_event(event=event, snapshots=snaps, pad_sec=5.0)
    assert "time_hcm" in md
    assert "100×10" in md or "100" in md
    assert render_snapshot_table(snaps).startswith("| time_hcm")
