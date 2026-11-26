"""FORMULAS §A10 — alert lifecycle (in-memory, single flush)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.analytics.alerts import (
    AlertExplanation,
    AlertLifecycle,
    FuturesContext,
    assign_severity,
)
from undercurrent.analytics.foreign_flow import (
    AGGRESSIVE_ACCUMULATION,
    FLOW_SPIKE,
    STEALTH_ACCUMULATION,
)


def _exp(**kw: object) -> AlertExplanation:
    base = dict(
        dnfv_vnd=1.0,
        z_a=1.0,
        s_pos=5.0,
        s_neg=0.0,
        h=4.0,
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


def test_edge_enter_and_no_repeat() -> None:
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=1)
    e1 = life.on_bar_class(
        cls=STEALTH_ACCUMULATION, ts=T0, explanation=_exp(), severity="WARN"
    )
    assert len(e1) == 1 and e1[0].action == "insert"
    assert e1[0].alert.direction == "BUY"
    e2 = life.on_bar_class(
        cls=STEALTH_ACCUMULATION,
        ts=T0 + timedelta(minutes=1),
        explanation=_exp(),
        severity="WARN",
    )
    assert e2 == []
    assert len(life.export()) == 1


def test_end_and_reopen_within_cooldown() -> None:
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=1)
    life.on_bar_class(cls=STEALTH_ACCUMULATION, ts=T0, explanation=_exp(), severity="WARN")
    end = life.on_bar_class(
        cls=None, ts=T0 + timedelta(minutes=2), explanation=_exp(), severity="WARN"
    )
    assert end and end[0].action == "end"
    assert end[0].alert.ended_at is not None
    gap_as_of = T0 + timedelta(minutes=2, seconds=30)
    # Closed gap must not look open (same row, ended_at set)
    a = life.export()[0]
    assert a.ended_at is not None and a.ended_at <= gap_as_of
    reopen_ts = T0 + timedelta(minutes=3)
    reopen = life.on_bar_class(
        cls=STEALTH_ACCUMULATION,
        ts=reopen_ts,
        explanation=_exp(),
        severity="WARN",
    )
    assert reopen and reopen[0].action == "reopen"
    assert reopen[0].alert.ended_at is None
    # Reopen moves ts so gap as-of no longer matches open-window query
    assert reopen[0].alert.ts == reopen_ts
    assert not (a.ts <= gap_as_of and (a.ended_at is None or a.ended_at > gap_as_of))
    # still one object
    assert len(life.export()) == 1


def test_escalation_parent() -> None:
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=1)
    life.on_bar_class(cls=STEALTH_ACCUMULATION, ts=T0, explanation=_exp(), severity="WARN")
    ev = life.on_bar_class(
        cls=AGGRESSIVE_ACCUMULATION,
        ts=T0 + timedelta(minutes=1),
        explanation=_exp(),
        severity="WARN",
    )
    kinds = [e.action for e in ev]
    assert "end" in kinds and "escalate" in kinds
    esc = next(e for e in ev if e.action == "escalate")
    assert esc.alert.parent_alert_id is not None
    assert len(life.export()) == 2  # stealth + aggressive


def test_spike_suppressed_when_class_open() -> None:
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=1)
    life.on_bar_class(cls=STEALTH_ACCUMULATION, ts=T0, explanation=_exp(), severity="WARN")
    sp = life.on_spike(ts=T0 + timedelta(minutes=1), dnfv=1e9, explanation=_exp())
    assert sp == []


def test_spike_point_alert() -> None:
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=1)
    sp = life.on_spike(ts=T0, dnfv=-1e6, explanation=_exp())
    assert len(sp) == 1
    assert sp[0].alert.alert_type == FLOW_SPIKE
    assert sp[0].alert.ended_at == T0
    assert sp[0].alert.direction == "SELL"
    assert len(life.export()) == 1


def test_severity_warmup_cap() -> None:
    assert (
        assign_severity(
            STEALTH_ACCUMULATION,
            z_a_day=3.0,
            day_z_high=2.0,
            warmup=["WARMUP_SAME_SESSION"],
            class_direction="acc",
        )
        == "INFO"
    )
    assert (
        assign_severity(
            STEALTH_ACCUMULATION,
            z_a_day=3.0,
            day_z_high=2.0,
            warmup=[],
            class_direction="acc",
        )
        == "HIGH"
    )


def test_block_insufficient() -> None:
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=1)
    life.on_bar_class(cls=STEALTH_ACCUMULATION, ts=T0, explanation=_exp(), severity="WARN")
    ev = life.on_bar_class(
        cls=STEALTH_ACCUMULATION,
        ts=T0 + timedelta(minutes=1),
        explanation=_exp(),
        severity="WARN",
        block_alerts=True,
    )
    assert ev and ev[0].action == "end"
    assert len(life.export()) == 1
