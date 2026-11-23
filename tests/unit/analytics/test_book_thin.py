"""FORMULAS §B10 — THIN_BOOK (hand oracles)."""

from __future__ import annotations

from undercurrent.analytics.book import BookParams, thin_book
from undercurrent.analytics.stats import empirical_pct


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


def test_thin_book_both_conditions() -> None:
    # Baseline depths [100,200,...,1000]; D=100 → empirical pct low
    # Hand: sample 10 values 100,200,...,1000; x=100
    # lt=0, eq=1 → pct=(0+0.5)/10=0.05 ≤ 0.10; spread_ticks=2 ≥ 2 → True
    baseline = [float(i * 100) for i in range(1, 11)]
    assert empirical_pct(100.0, baseline) == 0.05
    params = _params()
    assert (
        thin_book(
            depth_vnd_total=100.0,
            depth_baseline=baseline,
            spread_ticks=2.0,
            params=params,
        )
        is True
    )


def test_thin_book_false_if_spread_one() -> None:
    baseline = [float(i * 100) for i in range(1, 11)]
    params = _params()
    assert (
        thin_book(
            depth_vnd_total=100.0,
            depth_baseline=baseline,
            spread_ticks=1.0,
            params=params,
        )
        is False
    )


def test_thin_book_false_if_depth_not_thin() -> None:
    # x=1000 → pct high
    baseline = [float(i * 100) for i in range(1, 11)]
    # lt=9, eq=1 → (9+0.5)/10=0.95 > 0.10
    assert empirical_pct(1000.0, baseline) == 0.95
    params = _params()
    assert (
        thin_book(
            depth_vnd_total=1000.0,
            depth_baseline=baseline,
            spread_ticks=5.0,
            params=params,
        )
        is False
    )


def test_thin_book_empty_baseline_false() -> None:
    # Warm-up / no baseline → not thin (caller may flag WARMUP separately)
    params = _params()
    assert (
        thin_book(
            depth_vnd_total=10.0,
            depth_baseline=[],
            spread_ticks=5.0,
            params=params,
        )
        is False
    )
