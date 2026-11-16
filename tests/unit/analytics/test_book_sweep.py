"""FORMULAS §B9 — sweep detection + resilience τ_lb (hand oracles)."""

from __future__ import annotations

from undercurrent.analytics.book import (
    BookLevel,
    BookParams,
    BookSide,
    BookSnapshot,
    is_l1_sweep,
    tau_lb,
)


def _params(**over: object) -> BookParams:
    base = dict(
        wall_size_pct=0.90,
        wall_min_snapshots=2,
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


def test_l1_sweep_when_exec_consumes_full_l1() -> None:
    # prev ask L1 101@15; Exec_ask[101]=15 → sweep on ASK
    prev = _snap([(100.0, 10)], [(101.0, 15), (102.0, 25)])
    assert is_l1_sweep(prev, exec_map={101.0: 15}, side=BookSide.ASK) is True
    assert is_l1_sweep(prev, exec_map={101.0: 14}, side=BookSide.ASK) is False


def test_tau_lb_recovered() -> None:
    # Recovered at 12 s → τ_lb = τ_rec = 12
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
    # Not recovered by 120 s → CENSORED_CAP → τ_lb = 120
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
    # Phase ended at 45 s while still recovering → τ_lb = elapsed (45), not 120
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


def test_recovery_threshold_shares() -> None:
    # D_side(pre)=100; recover when D_side ≥ 0.8*100 = 80 shares
    params = _params(resilience_recovery_frac=0.8)
    pre = 100
    need = params.resilience_recovery_frac * pre
    assert need == 80.0
    assert 79 < need
    assert 80 >= need
