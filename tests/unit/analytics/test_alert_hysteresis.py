"""FORMULAS §A10 hysteresis — hold bars, per-direction cooldown, flip."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.analytics.alerts import (
    AlertExplanation,
    AlertLifecycle,
    FuturesContext,
)
from undercurrent.analytics.foreign_flow import (
    ACCUMULATION,
    AGGRESSIVE_ACCUMULATION,
    AGGRESSIVE_DISTRIBUTION,
    STEALTH_ACCUMULATION,
    STEALTH_DISTRIBUTION,
)


def _exp(
    *, s_pos: float = 5.0, s_neg: float = 0.0, h: float = 4.0, **kw: object
) -> AlertExplanation:
    base = dict(
        dnfv_vnd=1.0,
        z_a=1.0,
        s_pos=s_pos,
        s_neg=s_neg,
        h=h,
        r_run=0.01,
        c_sigma_run=0.01,
        stealth_c=1.0,
        fshare_pct=0.7,
        ru=None,
        room_tight=False,
        baseline_n=40,
        baseline_window="slot_prior_sessions",
        data_time_hcm="2026-11-16T10:00:00+07:00",
        futures_context=FuturesContext(),
        warmup=[],
    )
    base.update(kw)
    return AlertExplanation(**base)  # type: ignore[arg-type]


T0 = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)


def _hold(
    life: AlertLifecycle,
    cls: str,
    *,
    start: datetime,
    n: int,
    s_pos: float = 5.0,
    s_neg: float = 0.0,
) -> list:
    evs = []
    for i in range(n):
        evs.extend(
            life.on_bar_class(
                cls=cls,
                ts=start + timedelta(minutes=i),
                explanation=_exp(s_pos=s_pos, s_neg=s_neg),
                severity="WARN",
            )
        )
    return evs


def test_no_emit_until_min_hold_bars() -> None:
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=3)
    assert _hold(life, STEALTH_ACCUMULATION, start=T0, n=2) == []
    ev = life.on_bar_class(
        cls=STEALTH_ACCUMULATION,
        ts=T0 + timedelta(minutes=2),
        explanation=_exp(),
        severity="WARN",
    )
    assert len(ev) == 1 and ev[0].action == "insert"
    assert ev[0].alert.alert_type == STEALTH_ACCUMULATION


def test_subclass_is_latest_bar_at_emit() -> None:
    """Hold STEALTH then ACCUM on 3rd bar → emit ACCUMULATION (latest)."""
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=3)
    life.on_bar_class(
        cls=STEALTH_ACCUMULATION, ts=T0, explanation=_exp(), severity="WARN"
    )
    life.on_bar_class(
        cls=STEALTH_ACCUMULATION,
        ts=T0 + timedelta(minutes=1),
        explanation=_exp(),
        severity="WARN",
    )
    ev = life.on_bar_class(
        cls=ACCUMULATION,
        ts=T0 + timedelta(minutes=2),
        explanation=_exp(),
        severity="WARN",
    )
    assert len(ev) == 1 and ev[0].alert.alert_type == ACCUMULATION


def test_same_direction_subclass_no_new_alert() -> None:
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=3)
    _hold(life, STEALTH_ACCUMULATION, start=T0, n=3)
    assert len(life.export()) == 1
    ev = life.on_bar_class(
        cls=ACCUMULATION,
        ts=T0 + timedelta(minutes=3),
        explanation=_exp(),
        severity="WARN",
    )
    assert ev == []
    assert len(life.export()) == 1
    assert life.active_classification() is not None
    assert life.active_classification().alert_type == STEALTH_ACCUMULATION


def test_escalation_stealth_to_aggressive_bypasses() -> None:
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=3)
    _hold(life, STEALTH_ACCUMULATION, start=T0, n=3)
    ev = life.on_bar_class(
        cls=AGGRESSIVE_ACCUMULATION,
        ts=T0 + timedelta(minutes=3),
        explanation=_exp(),
        severity="WARN",
    )
    assert [e.action for e in ev] == ["end", "escalate"]
    assert len(life.export()) == 2


def test_direction_cooldown_shared_across_buy_classes() -> None:
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=3)
    _hold(life, STEALTH_ACCUMULATION, start=T0, n=3)
    life.on_bar_class(
        cls=None, ts=T0 + timedelta(minutes=3), explanation=_exp(), severity="WARN"
    )
    # Different buy subclass within cooldown → reopen same row (not a fresh insert)
    ev = _hold(
        life,
        AGGRESSIVE_ACCUMULATION,
        start=T0 + timedelta(minutes=4),
        n=3,
    )
    assert any(e.action == "reopen" for e in ev)
    assert not any(e.action == "insert" for e in ev)
    assert len(life.export()) == 1
    assert life.active_classification() is not None
    assert life.active_classification().alert_type == AGGRESSIVE_ACCUMULATION


def test_flip_needs_hold_bars_of_opposite() -> None:
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=3)
    _hold(life, STEALTH_ACCUMULATION, start=T0, n=3, s_pos=8.0, s_neg=0.0)
    # One bar of opposite — not enough
    ev1 = life.on_bar_class(
        cls=STEALTH_DISTRIBUTION,
        ts=T0 + timedelta(minutes=3),
        explanation=_exp(s_pos=0.0, s_neg=8.0),
        severity="WARN",
    )
    assert life.active_classification() is not None
    assert life.active_classification().alert_type == STEALTH_ACCUMULATION
    assert not any(e.action == "insert" for e in ev1)
    # Hold opposite 3 bars → end + insert DIST
    life.on_bar_class(
        cls=STEALTH_DISTRIBUTION,
        ts=T0 + timedelta(minutes=4),
        explanation=_exp(s_pos=0.0, s_neg=8.0),
        severity="WARN",
    )
    ev3 = life.on_bar_class(
        cls=AGGRESSIVE_DISTRIBUTION,
        ts=T0 + timedelta(minutes=5),
        explanation=_exp(s_pos=0.0, s_neg=9.0),
        severity="WARN",
    )
    actions = [e.action for e in ev3]
    assert "end" in actions
    assert "insert" in actions
    assert life.active_classification().alert_type == AGGRESSIVE_DISTRIBUTION
