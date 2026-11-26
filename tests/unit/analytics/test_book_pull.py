"""FORMULAS §B8 — wall registry + pull detection (hand oracles)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.analytics.book import (
    BookLevel,
    BookParams,
    BookSide,
    BookSnapshot,
    WallRegistry,
    detect_pull,
    price_limit_level,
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
        level_size_min_points=5,
        level_size_sample_cap=2000,
    )
    base.update(over)
    return BookParams(**base)  # type: ignore[arg-type]


def _ask_snap(levels: list[tuple[float, int]], bid: float = 100.0) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(bid, 10)],
        ask=[BookLevel(p, q) for p, q in levels],
    )


def test_wall_requires_min_snapshots_before_t0() -> None:
    # Baseline level sizes → pct90 threshold: large wall qty=1000 ≥ pct90
    # Present only 1 snapshot → not armed as wall (wall_min_snapshots=2)
    params = _params()
    reg = WallRegistry(level_size_baseline=[100, 120, 150, 200, 1000], params=params)
    t0 = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)
    snap = _ask_snap([(101.0, 50), (102.0, 50), (103.0, 1000)])
    reg.on_snapshot(snap, ts=t0, exchange="HOSE", floor=50.0, ceiling=200.0)
    # After 1 snap, wall at 103 not yet eligible (need ≥2 consecutive)
    assert reg.armed_wall(BookSide.ASK, 103.0) is None


def test_pull_fires_when_cancel_and_approach() -> None:
    # Hand oracle:
    # baseline sizes → pct90 ≈ large; wall at ask 21200
    # two *distinct* book states (qty 1000→1001) → armed; identical frames do not count
    params = _params()
    baseline = [100] * 9 + [1000]  # pct90 of 10 pts ≈ 1000 when wall_size_pct=0.90
    reg = WallRegistry(level_size_baseline=baseline, params=params)
    t_a = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)
    t_b = t_a + timedelta(seconds=1)
    t1 = t_a + timedelta(seconds=5)
    # Use HOSE mid-band prices (tick 50): wall at 21200, a1 from 21100 → 21150
    # dist(21200,21100)=2; dist(21200,21150)=1
    s1 = _ask_snap([(21100.0, 50), (21150.0, 50), (21200.0, 1000)], bid=21050.0)
    s2 = _ask_snap([(21100.0, 50), (21150.0, 50), (21200.0, 1001)], bid=21050.0)
    reg.on_snapshot(s1, ts=t_a, exchange="HOSE", floor=10000.0, ceiling=30000.0)
    reg.on_snapshot(s2, ts=t_b, exchange="HOSE", floor=10000.0, ceiling=30000.0)
    wall = reg.armed_wall(BookSide.ASK, 21200.0)
    assert wall is not None
    assert wall.qty0 == 1001
    assert wall.dist_t0 == 2
    # Cancel sum ≥ 0.8*1001; dist decreased 2→1; within 60s
    ev = detect_pull(
        wall=wall,
        t1=t1,
        net_cancel_qty=900,
        dist_t1=1,
        params=params,
    )
    assert ev is not None
    assert ev.side is BookSide.ASK
    assert ev.price == 21200.0
    assert ev.qty == 1001
    assert ev.qty_vnd == 21200.0 * 1001
    assert ev.dist_t0 == 2
    assert ev.dist_t1 == 1
    assert ev.dt_seconds == 4.0  # t1 - t0; t0 is second snap (t_b)


def test_identical_frames_do_not_count_toward_wall_min_snapshots() -> None:
    """Bug 1 — duplicate frames within age window must not arm a wall."""
    params = _params(wall_min_age_sec=1.0, l1_min_age_sec=3.0)
    baseline = [100] * 9 + [1000]
    reg = WallRegistry(level_size_baseline=baseline, params=params)
    t0 = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)
    s = _ask_snap([(21100.0, 50), (21150.0, 50), (21200.0, 1000)], bid=21050.0)
    # Four identical frames over 0.10 s (aggressor-echo pattern) — age < 1 s
    for _i, ms in enumerate((0, 30, 70, 100)):
        reg.on_snapshot(
            s,
            ts=t0 + timedelta(milliseconds=ms),
            exchange="HOSE",
            floor=10000.0,
            ceiling=30000.0,
        )
    assert reg.armed_wall(BookSide.ASK, 21200.0) is None
    # After age + persistence pulse on a later identical frame → arms
    reg.on_snapshot(
        s, ts=t0 + timedelta(seconds=1.1), exchange="HOSE", floor=10000.0, ceiling=30000.0
    )
    assert reg.armed_wall(BookSide.ASK, 21200.0) is not None


def test_aggressor_echo_suppresses_arm() -> None:
    """Bug 1 — exec ≥ 0.5·q at p around first_seen → ECHO_SUPPRESSED."""
    params = _params(wall_min_age_sec=0.0)
    baseline = [100] * 9 + [1000]
    reg = WallRegistry(level_size_baseline=baseline, params=params)
    t_a = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)
    t_b = t_a + timedelta(seconds=1)
    s1 = _ask_snap([(21100.0, 50), (21150.0, 50), (21200.0, 1000)], bid=21050.0)
    s2 = _ask_snap([(21100.0, 50), (21150.0, 50), (21200.0, 1001)], bid=21050.0)
    reg.on_snapshot(s1, ts=t_a, exchange="HOSE", floor=10000.0, ceiling=30000.0)
    # Σ Exec at 21200 (either side) ≥ 0.5·1001
    echo = {(BookSide.ASK, 21200.0): 600}
    reg.on_snapshot(
        s2,
        ts=t_b,
        exchange="HOSE",
        floor=10000.0,
        ceiling=30000.0,
        exec_since_first=echo,
    )
    assert reg.armed_wall(BookSide.ASK, 21200.0) is None
    assert reg.echo_suppressed_n >= 1


def test_no_pull_if_distance_not_decreased() -> None:
    params = _params()
    baseline = [100] * 9 + [1000]
    reg = WallRegistry(level_size_baseline=baseline, params=params)
    t_a = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)
    t_b = t_a + timedelta(seconds=1)
    s1 = _ask_snap([(21100.0, 50), (21150.0, 50), (21200.0, 1000)], bid=21050.0)
    s2 = _ask_snap([(21100.0, 50), (21150.0, 50), (21200.0, 1001)], bid=21050.0)
    reg.on_snapshot(s1, ts=t_a, exchange="HOSE", floor=10000.0, ceiling=30000.0)
    reg.on_snapshot(s2, ts=t_b, exchange="HOSE", floor=10000.0, ceiling=30000.0)
    wall = reg.armed_wall(BookSide.ASK, 21200.0)
    assert wall is not None
    ev = detect_pull(
        wall=wall,
        t1=t_b + timedelta(seconds=3),
        net_cancel_qty=900,
        dist_t1=wall.dist_t0,  # not decreased
        params=params,
    )
    assert ev is None


def test_price_limit_level_excluded_from_registry() -> None:
    params = _params()
    baseline = [100] * 9 + [1000]
    reg = WallRegistry(level_size_baseline=baseline, params=params)
    t_a = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)
    ceiling = 21200.0
    assert price_limit_level(21200.0, floor=10000.0, ceiling=ceiling) is True
    s = _ask_snap([(21100.0, 50), (21150.0, 50), (21200.0, 1000)], bid=21050.0)
    reg.on_snapshot(s, ts=t_a, exchange="HOSE", floor=10000.0, ceiling=ceiling)
    reg.on_snapshot(s, ts=t_a, exchange="HOSE", floor=10000.0, ceiling=ceiling)
    assert reg.armed_wall(BookSide.ASK, 21200.0) is None
