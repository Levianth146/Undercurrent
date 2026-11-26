"""FORMULAS §B11–§B12 — LIQUIDITY_TRAP enter/clear/HIGH/cooldown (hand oracles)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.analytics.alerts import (
    LIQUIDITY_TRAP,
    TrapExplanation,
    TrapLifecycle,
    assign_trap_severity,
)
from undercurrent.analytics.book import BookParams, BookSide, trap_fires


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


def _exp(*, side: str = "BID", **kw: object) -> TrapExplanation:
    base: dict[str, object] = dict(
        side=side,
        z_cr=3.5,
        pull_count_5m=2,
        pull_event_ids=[1, 2],
        thin_book_opposite=False,
        tau_lb=None,
        tau_censor=None,
        tau_pct90=None,
        baseline_n=40,
        baseline_window="slot_prior_sessions",
        data_time_hcm="2026-11-16T10:00:00+07:00",
        quality_flags=[],
        warmup=[],
    )
    base.update(kw)
    return TrapExplanation(**base)  # type: ignore[arg-type]


T0 = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)


def test_trap_fires_inside_outside_thresholds() -> None:
    p = _params()
    # Hand: pulls=2, z=3.0 → fire; pulls=1 → no; z=2.9 → no
    assert trap_fires(pull_count=2, z_cr=3.0, params=p) is True
    assert trap_fires(pull_count=1, z_cr=3.5, params=p) is False
    assert trap_fires(pull_count=2, z_cr=2.9, params=p) is False
    assert trap_fires(pull_count=2, z_cr=None, params=p) is False


def test_edge_enter_warn_no_repeat() -> None:
    life = TrapLifecycle(cooldown_min=10)
    e1 = life.on_bar(
        side=BookSide.BID,
        fire=True,
        ts=T0,
        explanation=_exp(),
        severity="WARN",
    )
    assert len(e1) == 1 and e1[0].action == "insert"
    assert e1[0].alert.alert_type == LIQUIDITY_TRAP
    assert e1[0].alert.side == "BID"
    assert e1[0].alert.severity == "WARN"
    e2 = life.on_bar(
        side=BookSide.BID,
        fire=True,
        ts=T0 + timedelta(minutes=1),
        explanation=_exp(),
        severity="WARN",
    )
    assert e2 == []
    assert len(life.export()) == 1


def test_clear_and_reopen_within_cooldown() -> None:
    life = TrapLifecycle(cooldown_min=10)
    life.on_bar(side="BID", fire=True, ts=T0, explanation=_exp(), severity="WARN")
    end = life.on_bar(
        side="BID",
        fire=False,
        ts=T0 + timedelta(minutes=2),
        explanation=_exp(pull_count_5m=0, z_cr=1.0),
        severity="WARN",
    )
    assert end and end[0].action == "end"
    assert end[0].alert.ended_at is not None
    reopen = life.on_bar(
        side="BID",
        fire=True,
        ts=T0 + timedelta(minutes=3),
        explanation=_exp(),
        severity="WARN",
    )
    assert reopen and reopen[0].action == "reopen"
    assert reopen[0].alert.ended_at is None
    assert len(life.export()) == 1


def test_warmup_info_severity() -> None:
    sev = assign_trap_severity(
        warmup=["WARMUP_SAME_SESSION"],
        thin_book_opposite=False,
        tau_lb=None,
        tau_pct90=None,
        tau_censor=None,
    )
    assert sev == "INFO"
    life = TrapLifecycle(cooldown_min=10)
    ev = life.on_bar(
        side="ASK",
        fire=True,
        ts=T0,
        explanation=_exp(side="ASK", warmup=["WARMUP_SAME_SESSION"]),
        severity=sev,
    )
    assert ev[0].alert.severity == "INFO"


def test_degenerate_baseline_no_fire_helper() -> None:
    # DEGENERATE_BASELINE → z_cr is None → trap_fires False (engine must not fire)
    assert trap_fires(pull_count=5, z_cr=None, params=_params()) is False


def test_high_via_opposite_thin() -> None:
    sev = assign_trap_severity(
        warmup=[],
        thin_book_opposite=True,
        tau_lb=10.0,
        tau_pct90=50.0,
        tau_censor=None,
    )
    assert sev == "HIGH"


def test_high_via_tau_lb_over_pct90() -> None:
    # Hand: tau_lb=100 > pct90=80 → HIGH; CENSORED_CAP 120 > 80 → HIGH
    assert (
        assign_trap_severity(
            warmup=[],
            thin_book_opposite=False,
            tau_lb=100.0,
            tau_pct90=80.0,
            tau_censor=None,
        )
        == "HIGH"
    )
    assert (
        assign_trap_severity(
            warmup=[],
            thin_book_opposite=False,
            tau_lb=120.0,
            tau_pct90=80.0,
            tau_censor="CENSORED_CAP",
        )
        == "HIGH"
    )


def test_phase_censored_below_pct90_not_high() -> None:
    # FORMULAS §B11: phase-censored τ_lb below pct90 is unknown, not slow
    assert (
        assign_trap_severity(
            warmup=[],
            thin_book_opposite=False,
            tau_lb=40.0,
            tau_pct90=80.0,
            tau_censor="CENSORED_PHASE",
        )
        == "WARN"
    )


def test_escalate_warn_to_high_parent_id() -> None:
    life = TrapLifecycle(cooldown_min=10)
    life.on_bar(side="BID", fire=True, ts=T0, explanation=_exp(), severity="WARN")
    ev = life.on_bar(
        side="BID",
        fire=True,
        ts=T0 + timedelta(minutes=1),
        explanation=_exp(thin_book_opposite=True),
        severity="HIGH",
    )
    kinds = {e.action for e in ev}
    assert "end" in kinds and "escalate" in kinds
    child = next(e.alert for e in ev if e.action == "escalate")
    assert child.severity == "HIGH"
    assert child.parent_alert_id is not None
    parent = next(a for a in life.export() if a.alert_id == child.parent_alert_id)
    assert parent.ended_at is not None


def test_bid_and_ask_both_kept_cross_link() -> None:
    life = TrapLifecycle(cooldown_min=10)
    life.on_bar(side="BID", fire=True, ts=T0, explanation=_exp(side="BID"), severity="WARN")
    life.on_bar(side="ASK", fire=True, ts=T0, explanation=_exp(side="ASK"), severity="WARN")
    life.cross_link_opposites()
    exported = life.export()
    assert len(exported) == 2
    bid = next(a for a in exported if a.side == "BID")
    ask = next(a for a in exported if a.side == "ASK")
    assert isinstance(bid.explanation, TrapExplanation)
    assert isinstance(ask.explanation, TrapExplanation)
    assert bid.explanation.opposite_alert_id == ask.alert_id
    assert ask.explanation.opposite_alert_id == bid.alert_id


def test_ended_by_phase() -> None:
    life = TrapLifecycle(cooldown_min=10)
    life.on_bar(side="BID", fire=True, ts=T0, explanation=_exp(), severity="WARN")
    ev = life.end_phase(ts=T0 + timedelta(hours=1))
    assert ev and ev[0].action == "end"
    a = ev[0].alert
    assert a.ended_at is not None
    assert isinstance(a.explanation, TrapExplanation)
    assert "ENDED_BY_PHASE" in a.explanation.quality_flags
