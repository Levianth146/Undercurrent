"""FORMULAS §B9 — sweep = L1 fully executed AND best moved; τ via spread+L1 queue."""

from __future__ import annotations

from undercurrent.analytics.book import (
    BookLevel,
    BookParams,
    BookSide,
    BookSnapshot,
    is_sweep,
    sweep_recovered,
    tau_lb,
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
    )
    base.update(over)
    return BookParams(**base)  # type: ignore[arg-type]


def _snap(
    bids: list[tuple[float, int]],
    asks: list[tuple[float, int]],
) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(price=p, qty=q) for p, q in bids],
        ask=[BookLevel(price=p, qty=q) for p, q in asks],
    )


def test_sweep_requires_full_l1_exec_and_best_moved() -> None:
    # Hand: prev a1=101@100; cur a1=102@100; Exec[101]=100 → sweep ASK
    prev = _snap([(100.0, 10)], [(101.0, 100), (102.0, 50)])
    cur = _snap([(100.0, 10)], [(102.0, 100), (103.0, 50)])
    assert (
        is_sweep(
            prev,
            cur,
            exec_map={101.0: 100},
            side=BookSide.ASK,
            ambiguous=False,
        )
        is True
    )
    # Full exec but best did not move → not a sweep
    cur_same = _snap([(100.0, 10)], [(101.0, 0), (102.0, 50)])
    # still a1=101 if qty 0 removed from book — use same best price present
    cur_same2 = _snap([(100.0, 10)], [(101.0, 1), (102.0, 50)])
    assert (
        is_sweep(
            prev,
            cur_same2,
            exec_map={101.0: 100},
            side=BookSide.ASK,
            ambiguous=False,
        )
        is False
    )
    _ = cur_same
    # Best moved but L1 not fully executed → not a sweep
    assert (
        is_sweep(
            prev,
            cur,
            exec_map={101.0: 50},
            side=BookSide.ASK,
            ambiguous=False,
        )
        is False
    )
    # AMBIGUOUS_EXEC → never
    assert (
        is_sweep(
            prev,
            cur,
            exec_map={101.0: 100},
            side=BookSide.ASK,
            ambiguous=True,
        )
        is False
    )


def test_sweep_bid_best_moved_down() -> None:
    prev = _snap([(100.0, 80), (99.0, 40)], [(101.0, 10)])
    cur = _snap([(99.0, 40), (98.0, 40)], [(101.0, 10)])
    assert (
        is_sweep(
            prev,
            cur,
            exec_map={100.0: 80},
            side=BookSide.BID,
            ambiguous=False,
        )
        is True
    )


def test_immediate_depth_refill_not_recovered() -> None:
    """Old §B9 used side depth shares → τ≈0 when L2 scrolls into L1.

    New: recovery needs spread ≤ s_pre AND best-quote qty ≥ 0.8·Q_pre.
    After sweep, L2 becomes new L1 with full qty but spread is wider → not recovered.
    """
    params = _params()
    # pre: mid 100.5, spread_ticks=1 (tick=1), Q_pre=100 at ask 101
    # post-sweep: ask 102@100, bid 100 → spread_ticks=2 > s_pre=1 → not recovered
    # even though visible depth shares may still look "full"
    s_pre = 1.0
    q_pre = 100
    post = _snap([(100.0, 10), (99.0, 20), (98.0, 30)], [(102.0, 100), (103.0, 50), (104.0, 50)])
    assert (
        sweep_recovered(
            post,
            side=BookSide.ASK,
            s_pre=s_pre,
            q_pre=q_pre,
            tick_size=1.0,
            params=params,
        )
        is False
    )
    # True recovery: best ask returns to 101 with qty ≥ 80, spread back to 1
    recovered = _snap([(100.0, 10)], [(101.0, 80), (102.0, 50)])
    assert (
        sweep_recovered(
            recovered,
            side=BookSide.ASK,
            s_pre=s_pre,
            q_pre=q_pre,
            tick_size=1.0,
            params=params,
        )
        is True
    )
    # Qty short of 0.8·Q_pre even with tight spread → not recovered
    thin_l1 = _snap([(100.0, 10)], [(101.0, 50), (102.0, 50)])
    assert (
        sweep_recovered(
            thin_l1,
            side=BookSide.ASK,
            s_pre=s_pre,
            q_pre=q_pre,
            tick_size=1.0,
            params=params,
        )
        is False
    )


def test_tau_lb_recovered() -> None:
    params = _params()
    assert (
        tau_lb(
            recovered=True,
            tau_rec=12.0,
            elapsed_sec=12.0,
            censor=None,
            params=params,
        )
        == 12.0
    )


def test_tau_lb_censored_cap() -> None:
    params = _params()
    assert (
        tau_lb(
            recovered=False,
            tau_rec=None,
            elapsed_sec=120.0,
            censor="CENSORED_CAP",
            params=params,
        )
        == 120.0
    )


def test_tau_lb_censored_phase_uses_elapsed() -> None:
    params = _params()
    assert (
        tau_lb(
            recovered=False,
            tau_rec=None,
            elapsed_sec=45.0,
            censor="CENSORED_PHASE",
            params=params,
        )
        == 45.0
    )


def test_tau_lb_still_recovering_uses_elapsed() -> None:
    params = _params()
    assert (
        tau_lb(
            recovered=False,
            tau_rec=None,
            elapsed_sec=30.0,
            censor=None,
            params=params,
        )
        == 30.0
    )


def test_tau_lb_never_exceeds_120() -> None:
    params = _params()
    assert (
        tau_lb(
            recovered=True,
            tau_rec=5404.6,
            elapsed_sec=5404.6,
            censor=None,
            params=params,
        )
        == 120.0
    )
    assert (
        tau_lb(
            recovered=False,
            tau_rec=None,
            elapsed_sec=5404.6,
            censor="CENSORED_PHASE",
            params=params,
        )
        == 120.0
    )
