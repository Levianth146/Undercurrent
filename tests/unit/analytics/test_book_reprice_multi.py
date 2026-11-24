"""FORMULAS §B8.1 REPRICE + §B8.4 MULTI_LEVEL_PULL — hand oracles (FPT/VHM shapes)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.analytics.book import (
    BookLevel,
    BookParams,
    BookSide,
    BookSnapshot,
    MultiLevelPullEvent,
    WallState,
    classify_reprice,
    detect_multi_level_pull,
    detect_pull,
    is_level_shift_suppressed,
    reprice_dest_confirmed,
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
        reprice_moved_frac=0.50,
        reprice_look_max_sec=1.0,
        reprice_max_ticks=3,
        multi_pull_enabled=True,
        multi_pull_min_levels=2,
        multi_pull_max_sec=1.0,
        multi_pull_level_frac=0.50,
        multi_level_shift_frac=0.10,
        qty_max_lookback_frames=32,
    )
    base.update(over)
    return BookParams(**base)  # type: ignore[arg-type]


def test_fpt_shaped_reprice_not_pull() -> None:
    """FPT BID 44150: GrossDrop 170500, Moved 104900 → REPRICE; cancelled_net 65600."""
    params = _params()
    t0 = datetime(2026, 11, 23, 3, 12, 50, tzinfo=UTC)
    t1 = datetime(2026, 11, 23, 3, 12, 53, 365000, tzinfo=UTC)
    wall = WallState(
        side=BookSide.BID,
        price=44150.0,
        t0=t0,
        qty0=179_000,
        dist_t0=1,
        consecutive=2,
    )
    snap_t0 = BookSnapshot(
        bid=[BookLevel(44100.0, 50_000), BookLevel(44150.0, 179_000), BookLevel(44000.0, 10_000)],
        ask=[BookLevel(44300.0, 20_000)],
    )
    snap_t1 = BookSnapshot(
        bid=[BookLevel(44200.0, 104_900), BookLevel(44150.0, 8_500), BookLevel(44000.0, 10_000)],
        ask=[BookLevel(44300.0, 20_000)],
    )
    gross = 179_000 - 8_500
    rep = classify_reprice(
        wall=wall,
        t1=t1,
        gross_drop=gross,
        snap_t0=snap_t0,
        snap_t1=snap_t1,
        opposite_touch=44300.0,
        params=params,
        exchange="HOSE",
        config={
            "tick_size": {
                "HOSE": [
                    {"below": 10000, "tick": 10},
                    {"below": 50000, "tick": 50},
                    {"below": None, "tick": 100},
                ]
            }
        },
    )
    assert rep is not None
    assert rep.new_price == 44200.0
    assert rep.moved_qty == 104_900
    assert rep.cancelled_net == 65_600
    assert reprice_dest_confirmed(qty_dest_next=104_900, moved_qty=104_900)
    pull = detect_pull(
        wall=wall,
        t1=t1,
        net_cancel_qty=rep.cancelled_net,
        dist_t1=0,
        params=params,
    )
    assert pull is None


def test_vhm_shaped_multi_level_pull() -> None:
    """VHM ASK 11:17:01 — drops 69%/53%/88% of three levels; total 370k."""
    params = _params()
    t1 = datetime(2026, 11, 23, 4, 17, 1, tzinfo=UTC)
    drops = [
        (60500.0, 302_500, 210_000, True, True),
        (60600.0, 208_200, 110_000, True, True),
        (60700.0, 57_100, 50_000, False, True),
    ]
    multi = detect_multi_level_pull(
        side=BookSide.ASK,
        t1=t1,
        level_drops=drops,
        wall_qty_threshold=50_000.0,
        params=params,
        qty_t1_by_price={60500.0: 92_500, 60600.0: 98_200, 60700.0: 7_100},
    )
    assert isinstance(multi, MultiLevelPullEvent)
    assert multi.total_qty == 370_000
    assert abs(multi.total_vnd - (60500 * 210000 + 60600 * 110000 + 60700 * 50000)) < 1
    wall = WallState(
        side=BookSide.ASK,
        price=60500.0,
        t0=t1 - timedelta(seconds=5),
        qty0=302_500,
        dist_t0=0,
        consecutive=2,
    )
    assert (
        detect_pull(
            wall=wall,
            t1=t1,
            net_cancel_qty=210_000,
            dist_t1=0,
            params=params,
            at_touch=True,
        )
        is None
    )


def test_level_shift_suppresses_multi() -> None:
    """FPT-shaped adjacent qty swap: Σ almost unchanged → LEVEL_SHIFT_SUPPRESSED."""
    params = _params()
    t1 = datetime(2026, 11, 23, 2, 17, 22, tzinfo=UTC)
    assert is_level_shift_suppressed(
        qty_t0_sum=25_600, qty_t1_sum=24_900, params=params
    )
    multi = detect_multi_level_pull(
        side=BookSide.BID,
        t1=t1,
        level_drops=[
            (45050.0, 3_300, 2_700, True, True),
            (45100.0, 22_300, 21_700, True, True),
        ],
        wall_qty_threshold=1_000.0,
        params=params,
        qty_t1_by_price={45050.0: 24_300, 45100.0: 600},
        qty_cluster_t0_by_price={45050.0: 3_300, 45100.0: 22_300},
    )
    assert multi == "LEVEL_SHIFT_SUPPRESSED"


def test_multi_requires_age_on_every_level() -> None:
    params = _params()
    t1 = datetime(2026, 11, 23, 4, 17, 1, tzinfo=UTC)
    drops = [
        (60500.0, 302_500, 210_000, True, True),
        (60600.0, 208_200, 110_000, True, False),
        (60700.0, 57_100, 50_000, False, True),
    ]
    multi = detect_multi_level_pull(
        side=BookSide.ASK,
        t1=t1,
        level_drops=drops,
        wall_qty_threshold=50_000.0,
        params=params,
        qty_t1_by_price={60500.0: 0, 60600.0: 0, 60700.0: 0},
    )
    assert isinstance(multi, MultiLevelPullEvent)
    assert multi.total_qty == 260_000
    drops1 = [
        (60500.0, 302_500, 210_000, True, True),
        (60600.0, 208_200, 110_000, True, False),
        (60700.0, 57_100, 50_000, False, False),
    ]
    assert (
        detect_multi_level_pull(
            side=BookSide.ASK,
            t1=t1,
            level_drops=drops1,
            wall_qty_threshold=50_000.0,
            params=params,
            qty_t1_by_price={60500.0: 0, 60600.0: 0, 60700.0: 0},
        )
        is None
    )


def test_l1_at_touch_pull_when_frac_met() -> None:
    params = _params()
    t0 = datetime(2026, 11, 23, 4, 0, tzinfo=UTC)
    wall = WallState(
        side=BookSide.ASK,
        price=60500.0,
        t0=t0,
        qty0=100_000,
        dist_t0=0,
        consecutive=2,
    )
    assert (
        detect_pull(
            wall=wall, t1=t0 + timedelta(seconds=2), net_cancel_qty=90_000, dist_t1=0, params=params
        )
        is None
    )
    ev = detect_pull(
        wall=wall,
        t1=t0 + timedelta(seconds=2),
        net_cancel_qty=90_000,
        dist_t1=0,
        params=params,
        at_touch=True,
    )
    assert ev is not None
    assert ev.at_touch is True
