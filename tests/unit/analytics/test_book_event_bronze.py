"""Events must carry price + bronze_refs; book_inspect works on any event id."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.analytics.book import BookLevel, BookSnapshot
from undercurrent.analytics.book_inspect import inspect_event
from undercurrent.engine.book_integrity_module import BookIntegrityModule, parse_bronze_ref


def test_parse_bronze_ref() -> None:
    assert parse_bronze_ref("neo_2026-11-16.jsonl.zst:42") == {
        "file": "neo_2026-11-16.jsonl.zst",
        "seq": 42,
    }


def test_sweep_event_has_price_and_bronze_refs() -> None:
    """Drive two snaps that form a §B9 sweep; event must have price + bronze_refs."""
    mod = BookIntegrityModule(
        session_date=__import__("datetime").date(2026, 11, 16),
        config_hash="test",
        run_id="REPLAY-test",
        analytics={
            "book": {
                "wall_size_pct": 0.90,
                "wall_min_snapshots": 2,
                "pull_removed_frac": 0.8,
                "pull_max_seconds": 60.0,
                "thin_book_depth_pct": 0.10,
                "thin_book_spread_ticks": 2.0,
                "resilience_recovery_frac": 0.8,
                "resilience_censor_sec": 120.0,
                "trap_window_min": 5.0,
                "trap_min_pulls": 2,
                "trap_cancel_z": 3.0,
                "cooldown_min": 10.0,
            }
        },
        market_rules={
            "tick_size": {
                "HOSE": [
                    {"below": 10000, "tick": 10},
                    {"below": 50000, "tick": 50},
                    {"below": None, "tick": 100},
                ]
            },
            "continuous_phases": ["CONT_AM", "CONT_PM"],
        },
    )
    t0 = datetime(2026, 11, 16, 2, 30, 0, tzinfo=UTC)
    # Prices in VND with tick 10: 25000 band uses tick 50 — use 10000/10010 (tick 10)
    prev = BookSnapshot(
        bid=[BookLevel(10000.0, 100)],
        ask=[BookLevel(10010.0, 200), BookLevel(10020.0, 100)],
    )
    cur = BookSnapshot(
        bid=[BookLevel(10000.0, 100)],
        ask=[BookLevel(10020.0, 200), BookLevel(10030.0, 100)],
    )
    # Seed prev
    mod.on_snapshot(
        "HPG",
        prev,
        ts=t0,
        phase="CONT_AM",
        cum_vol=1000,
        cum_val=10_000_000.0,
        last=10005.0,
        floor=9000.0,
        ceiling=11000.0,
        exchange="HOSE",
        bronze_ref={"file": "f.zst", "seq": 1},
    )
    # ΔV = 200 consumes L1 ask 10010@200; best moves to 10020
    mod.on_snapshot(
        "HPG",
        cur,
        ts=t0 + timedelta(seconds=1),
        phase="CONT_AM",
        cum_vol=1200,
        cum_val=12_002_000.0,
        last=10020.0,
        floor=9000.0,
        ceiling=11000.0,
        exchange="HOSE",
        bronze_ref={"file": "f.zst", "seq": 2},
    )
    # Open sweep exists; close via CENSORED_CAP by jumping time
    later = BookSnapshot(
        bid=[BookLevel(10000.0, 100)],
        ask=[BookLevel(10020.0, 200), BookLevel(10030.0, 100)],
    )
    mod.on_snapshot(
        "HPG",
        later,
        ts=t0 + timedelta(seconds=121),
        phase="CONT_AM",
        cum_vol=1200,
        cum_val=12_002_000.0,
        last=10020.0,
        floor=9000.0,
        ceiling=11000.0,
        exchange="HOSE",
        bronze_ref={"file": "f.zst", "seq": 3},
    )
    mod.flush_lookahead()
    sweeps = [e for e in mod.events if e["kind"] == "SWEEP"]
    assert sweeps, "expected at least one SWEEP"
    ev = sweeps[0]
    assert ev["price"] == 10010.0
    refs = ev["details"]["bronze_refs"]
    assert len(refs) >= 2
    assert refs[0]["file"] == "f.zst" and refs[0]["seq"] == 1
    assert refs[1]["seq"] == 2
    # book_inspect on this event id shape
    snaps = [
        {
            "ts": t0,
            "bid_px_1": 10000,
            "bid_qty_1": 100,
            "ask_px_1": 10010,
            "ask_qty_1": 200,
            "cum_vol": 1000,
            "last_px": 10005,
            "bronze_ref": "f.zst:1",
        },
        {
            "ts": t0 + timedelta(seconds=1),
            "bid_px_1": 10000,
            "bid_qty_1": 100,
            "ask_px_1": 10020,
            "ask_qty_1": 200,
            "cum_vol": 1200,
            "last_px": 10020,
            "bronze_ref": "f.zst:2",
        },
    ]
    md = inspect_event(event=ev, snapshots=snaps, pad_sec=5.0)
    assert "event_id=" in md
    assert "10010" in md or "10020" in md


def test_futures_no_sweep_events() -> None:
    mod = BookIntegrityModule(
        session_date=__import__("datetime").date(2026, 11, 16),
        config_hash="test",
        run_id="REPLAY-test",
        analytics={
            "book": {
                "wall_size_pct": 0.90,
                "wall_min_snapshots": 2,
                "pull_removed_frac": 0.8,
                "pull_max_seconds": 60.0,
                "thin_book_depth_pct": 0.10,
                "thin_book_spread_ticks": 2.0,
                "resilience_recovery_frac": 0.8,
                "resilience_censor_sec": 120.0,
                "trap_window_min": 5.0,
                "trap_min_pulls": 2,
                "trap_cancel_z": 3.0,
                "cooldown_min": 10.0,
            }
        },
        market_rules={
            "tick_size": {"FUTURE_INDEX_POINTS": 0.1, "HNX_DERIV": 0.1},
            "continuous_phases": ["CONT_AM", "CONT_PM"],
        },
    )
    t0 = datetime(2026, 11, 16, 2, 0, 0, tzinfo=UTC)
    prev = BookSnapshot(
        bid=[BookLevel(1000.0, 10)],
        ask=[BookLevel(1000.1, 50), BookLevel(1000.2, 50)],
    )
    cur = BookSnapshot(
        bid=[BookLevel(1000.0, 10)],
        ask=[BookLevel(1000.2, 50), BookLevel(1000.3, 50)],
    )
    mod.on_snapshot(
        "41I1GB000",
        prev,
        ts=t0,
        phase="CONT_AM",
        cum_vol=10,
        cum_val=10000.0,
        last=1000.05,
        floor=900.0,
        ceiling=1100.0,
        exchange="HNX_DERIV",
        bronze_ref={"file": "f", "seq": 1},
    )
    mod.on_snapshot(
        "41I1GB000",
        cur,
        ts=t0 + timedelta(seconds=1),
        phase="CONT_AM",
        cum_vol=60,
        cum_val=60050.0,
        last=1000.2,
        floor=900.0,
        ceiling=1100.0,
        exchange="HNX_DERIV",
        bronze_ref={"file": "f", "seq": 2},
    )
    assert mod.events == []
