"""Look-ahead: truncating future bars must not change metrics/alerts at b."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.analytics.alerts import AlertExplanation, AlertLifecycle, FuturesContext
from undercurrent.analytics.foreign_flow import (
    STEALTH_ACCUMULATION,
    CusumSessionState,
    classify,
)


def _run(n_bars: int) -> tuple[list[float], list[str]]:
    st = CusumSessionState()
    life = AlertLifecycle(cooldown_min=10, min_hold_bars=3)
    t0 = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)
    spos: list[float] = []
    actions: list[str] = []
    exp = AlertExplanation(
        dnfv_vnd=1.0,
        z_a=2.0,
        s_pos=0.0,
        s_neg=0.0,
        h=4.0,
        r_run=0.001,
        c_sigma_run=0.01,
        stealth_c=1.0,
        fshare_pct=0.7,
        ru=None,
        room_tight=False,
        baseline_n=40,
        baseline_window="slot",
        data_time_hcm="x",
        futures_context=FuturesContext(),
    )
    for i in range(n_bars):
        z = 2.0  # accumulates
        st.step(z, k=0.5, h=4.0, mid=100.0 + i, eligible=True)
        spos.append(st.s_pos)
        cls = classify(
            s_pos=st.s_pos,
            s_neg=st.s_neg,
            z_a=z,
            r_run=0.001,
            sigma_run=0.01,
            fshare_pct=0.7,
            h=4.0,
            stealth_c=1.0,
            fshare_min_pct=0.6,
            spike_z=3.5,
        )
        if cls == STEALTH_ACCUMULATION:
            ev = life.on_bar_class(
                cls=cls,
                ts=t0 + timedelta(minutes=i),
                explanation=exp,
                severity="WARN",
            )
            actions.extend(e.action for e in ev)
        else:
            ev = life.on_bar_class(
                cls=None if cls is None else cls,
                ts=t0 + timedelta(minutes=i),
                explanation=exp,
                severity="WARN",
            )
            actions.extend(e.action for e in ev)
    return spos, actions


def test_truncate_after_b_unchanged() -> None:
    full_s, full_a = _run(20)
    trunc_s, trunc_a = _run(10)
    assert trunc_s == full_s[:10]
    # alert actions up to bar 10 must match prefix of full when class first enters
    assert trunc_a == full_a[: len(trunc_a)] or trunc_a == full_a
