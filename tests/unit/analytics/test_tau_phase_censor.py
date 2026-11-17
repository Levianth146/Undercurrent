"""§B9 — sweep still open at CONT phase end is CENSORED_PHASE; τ_lb ≤ 120."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from undercurrent.analytics.book import CENSORED_PHASE, BookLevel, BookSnapshot
from undercurrent.engine.book_integrity_module import BookIntegrityModule

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _mod() -> BookIntegrityModule:
    return BookIntegrityModule(
        session_date=date(2026, 11, 17),
        config_hash="test-tau-phase",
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


def test_sweep_at_112930_censored_at_cont_am_end() -> None:
    """Sweep at 11:29:30; still recovering at lunch → CENSORED_PHASE, τ_lb ≤ 120."""
    mod = _mod()
    t_sweep = datetime(2026, 11, 17, 11, 29, 30, tzinfo=HCM)
    # Seed L1 ask then sweep it (best moves up, full L1 exec via Δvol)
    prev = BookSnapshot(
        bid=[BookLevel(10000.0, 100)],
        ask=[BookLevel(10010.0, 200), BookLevel(10020.0, 100)],
    )
    swept = BookSnapshot(
        bid=[BookLevel(10000.0, 100)],
        ask=[BookLevel(10020.0, 50), BookLevel(10030.0, 100)],
    )
    # Need look-ahead: feed prev twice then swept so interval processes
    mod.on_snapshot(
        "HPG",
        prev,
        ts=t_sweep - timedelta(seconds=2),
        phase="CONT_AM",
        cum_vol=1000,
        cum_val=10_000_000.0,
        last=10005.0,
        floor=9000.0,
        ceiling=11000.0,
        exchange="HOSE",
        bronze_ref={"file": "f.zst", "seq": 1},
    )
    mod.on_snapshot(
        "HPG",
        prev,
        ts=t_sweep - timedelta(seconds=1),
        phase="CONT_AM",
        cum_vol=1000,
        cum_val=10_000_000.0,
        last=10005.0,
        floor=9000.0,
        ceiling=11000.0,
        exchange="HOSE",
        bronze_ref={"file": "f.zst", "seq": 2},
    )
    mod.on_snapshot(
        "HPG",
        swept,
        ts=t_sweep,
        phase="CONT_AM",
        cum_vol=1200,  # ΔV=200 consumes L1@200
        cum_val=12_002_000.0,
        last=10020.0,
        floor=9000.0,
        ceiling=11000.0,
        exchange="HOSE",
        bronze_ref={"file": "f.zst", "seq": 3},
    )
    # Confirm look-ahead processes the sweep-opening interval
    mod.on_snapshot(
        "HPG",
        swept,
        ts=t_sweep + timedelta(seconds=1),
        phase="CONT_AM",
        cum_vol=1200,
        cum_val=12_002_000.0,
        last=10020.0,
        floor=9000.0,
        ceiling=11000.0,
        exchange="HOSE",
        bronze_ref={"file": "f.zst", "seq": 4},
    )
    st = mod._states["HPG"]
    assert st.open_sweeps, "expected an open sweep before phase end"

    # CONT_AM ends ~11:30 — censor; do NOT carry into afternoon recovery
    phase_end = datetime(2026, 11, 17, 11, 30, 0, tzinfo=HCM)
    mod.end_session_phase(ts=phase_end)

    sweeps = [e for e in mod.events if e.get("kind") == "SWEEP"]
    assert sweeps, "expected SWEEP event at phase end"
    det = sweeps[-1]["details"]
    assert det.get("tau_censor") == CENSORED_PHASE
    assert float(det["tau_lb"]) <= 120.0
    assert float(det["tau_lb"]) == (phase_end - t_sweep).total_seconds()
    assert not st.open_sweeps

    # Afternoon frame must not reopen / inflate τ across lunch
    afternoon = datetime(2026, 11, 17, 13, 5, 0, tzinfo=HCM)
    recovered = BookSnapshot(
        bid=[BookLevel(10000.0, 100)],
        ask=[BookLevel(10010.0, 200), BookLevel(10020.0, 100)],
    )
    mod.on_snapshot(
        "HPG",
        recovered,
        ts=afternoon,
        phase="CONT_PM",
        cum_vol=1200,
        cum_val=12_002_000.0,
        last=10010.0,
        floor=9000.0,
        ceiling=11000.0,
        exchange="HOSE",
        bronze_ref={"file": "f.zst", "seq": 5},
    )
    taus = [
        float((e.get("details") or {})["tau_lb"])
        for e in mod.events
        if e.get("kind") == "SWEEP" and (e.get("details") or {}).get("tau_lb") is not None
    ]
    assert taus and max(taus) <= 120.0
