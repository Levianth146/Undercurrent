"""F005 smoke: BookIntegrityModule deterministic hash on a tiny hand sequence.

DB optional — dry in-memory path. bars_hash may change after §B5 attribution
refine (documented in F003 notes); this test locks book_events_alerts_hash.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import yaml

from undercurrent.analytics.book import BookLevel, BookSnapshot
from undercurrent.engine.book_integrity_module import BookIntegrityModule
from undercurrent.store.repositories import book_events_alerts_hash


def _load_analytics() -> dict:
    path = Path("configs/analytics.yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _snap(
    bids: list[tuple[float, int]],
    asks: list[tuple[float, int]],
) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(p, q) for p, q in bids],
        ask=[BookLevel(p, q) for p, q in asks],
    )


def _run_once() -> str:
    analytics = _load_analytics()
    # Prior ≥5 sessions + ≥ min_points so walls can arm (not same-session warm-up)
    level_bl = [50.0] * 299 + [1000.0]
    depth_bl = [float(i * 1_000_000) for i in range(1, 40)]
    mod = BookIntegrityModule(
        session_date=date(2026, 11, 16),
        config_hash="testcfg",
        run_id="REPLAY-test",
        analytics=analytics,
        level_size_baseline=level_bl,
        prior_level_size_sessions=5,
        depth_baseline=depth_bl,
        cancel_ratio_baseline_bid=[0.01] * 40,
        cancel_ratio_baseline_ask=[0.01] * 40,
        tau_baseline=[10.0] * 40,
    )
    t0 = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)
    # Two identical snaps (arm walls) then a quiet third
    s = _snap(
        [(21050.0, 100), (21000.0, 100), (20950.0, 100)],
        [(21100.0, 100), (21150.0, 100), (21200.0, 100)],
    )
    for i in range(3):
        mod.on_snapshot(
            "HPG",
            s,
            ts=t0 + timedelta(seconds=i),
            phase="CONT_AM",
            cum_vol=1000 + i,
            cum_val=float((1000 + i) * 21100),
            last=21100.0,
            floor=10000.0,
            ceiling=30000.0,
            exchange="HOSE",
        )
    mod.flush_lookahead()
    bar_ts = t0 + timedelta(minutes=1)
    mod.on_bar("HPG", bar_ts)
    # Futures: metrics ok, no trap
    mod.on_snapshot(
        "41I1GB000",
        s,
        ts=t0,
        phase="CONT",
        cum_vol=10,
        cum_val=1e6,
        last=21100.0,
        floor=10000.0,
        ceiling=30000.0,
        exchange="HNX_DERIV",
    )
    mod.on_bar("41I1GB000", bar_ts)
    assert all(a.get("symbol") != "41I1GB000" for a in mod.alerts)
    return book_events_alerts_hash(mod.events, mod.metrics, mod.alerts)


def test_book_integrity_hash_stable_across_two_runs() -> None:
    h1 = _run_once()
    h2 = _run_once()
    assert h1 == h2
    assert len(h1) == 64
