"""§B8 level-size cold-start: same-session expanding sample + reservoir cap."""

from __future__ import annotations

from undercurrent.analytics.book import (
    WARMUP_SAME_SESSION,
    BookLevel,
    BookParams,
    BookSide,
    BookSnapshot,
    WallRegistry,
    reservoir_add,
    snap_level_qtys,
)


def _params(**over: object) -> BookParams:
    base = dict(
        wall_size_pct=0.90,
        wall_min_snapshots=2,
        wall_min_age_sec=0.0,
        l1_min_age_sec=0.0,
        echo_lookback_sec=2.0,
        echo_exec_frac=0.50,
        pull_removed_frac=0.8,
        pull_max_seconds=60.0,
        thin_book_depth_pct=0.10,
        thin_book_spread_ticks=2.0,
        resilience_recovery_frac=0.8,
        resilience_censor_sec=120.0,
        trap_window_min=5.0,
        trap_min_pulls=2,
        trap_cancel_z=3.0,
        cooldown_min=10.0,
        level_size_min_points=12,
        level_size_sample_cap=20,
    )
    base.update(over)
    return BookParams(**base)  # type: ignore[arg-type]


def test_snap_level_qtys_l1_l3_both_sides() -> None:
    snap = BookSnapshot(
        bid=[BookLevel(100.0, 10), BookLevel(99.0, 20), BookLevel(98.0, 30)],
        ask=[BookLevel(101.0, 11), BookLevel(102.0, 22), BookLevel(103.0, 33)],
    )
    assert snap_level_qtys(snap) == [10.0, 20.0, 30.0, 11.0, 22.0, 33.0]


def test_reservoir_add_caps_and_is_deterministic() -> None:
    a: list[float] = []
    b: list[float] = []
    seen_a = seen_b = 0
    for batch in ([1.0, 2.0, 3.0], [4.0, 5.0, 6.0], [7.0] * 30):
        seen_a = reservoir_add(a, batch, seen=seen_a, max_n=10, rng_seed=7)
        seen_b = reservoir_add(b, batch, seen=seen_b, max_n=10, rng_seed=7)
    assert len(a) == 10
    assert a == b
    assert seen_a == 36


def test_warmup_registry_needs_min_points_before_arm() -> None:
    params = _params()
    reg = WallRegistry(level_size_baseline=[], params=params, level_size_warmup=True)
    assert (
        reg.pull_absence_reason(side=BookSide.ASK, pull_count=0) == WARMUP_SAME_SESSION
    )
    # 11 points < 12 → still no wall threshold
    reg.ingest_level_sizes([50.0] * 11)
    from datetime import UTC, datetime

    t = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)
    snap = BookSnapshot(
        bid=[BookLevel(21050.0, 10)],
        ask=[BookLevel(21100.0, 50), BookLevel(21150.0, 50), BookLevel(21200.0, 1000)],
    )
    reg.on_snapshot(snap, ts=t, exchange="HOSE", floor=10000.0, ceiling=30000.0)
    assert reg.armed_wall(BookSide.ASK, 21200.0) is None
    # Cross min_points with one more ingest (from a prior snap)
    reg.ingest_level_sizes([50.0])
    from datetime import timedelta

    snap2 = BookSnapshot(
        bid=[BookLevel(21050.0, 10)],
        ask=[BookLevel(21100.0, 50), BookLevel(21150.0, 50), BookLevel(21200.0, 1001)],
    )
    reg.on_snapshot(snap, ts=t, exchange="HOSE", floor=10000.0, ceiling=30000.0)
    reg.on_snapshot(
        snap2, ts=t + timedelta(seconds=1), exchange="HOSE", floor=10000.0, ceiling=30000.0
    )
    assert reg.armed_wall(BookSide.ASK, 21200.0) is not None
