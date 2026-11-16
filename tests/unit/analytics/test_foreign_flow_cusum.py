"""FORMULAS §A4 / §A9 — CUSUM session state."""

from __future__ import annotations

from undercurrent.analytics.foreign_flow import CusumSessionState


def test_cusum_reset_and_update() -> None:
    st = CusumSessionState()
    st.step(2.0, k=0.5, h=4.0, mid=100.0, eligible=True)
    # S+ = max(0, 0+2-0.5)=1.5
    assert st.s_pos == 1.5
    assert st.s_neg == 0.0


def test_cusum_skip_missing_carry() -> None:
    st = CusumSessionState()
    st.step(3.0, k=0.5, h=4.0, mid=100.0, eligible=True)
    pos = st.s_pos
    st.step(10.0, k=0.5, h=4.0, mid=101.0, eligible=False)
    assert st.s_pos == pos


def test_cusum_no_trade_decays() -> None:
    st = CusumSessionState()
    st.step(3.0, k=0.5, h=4.0, mid=100.0, eligible=True)
    assert st.s_pos == 2.5
    # quiet minute z=0 → S+ = max(0, 2.5+0-0.5)=2.0
    st.step(0.0, k=0.5, h=4.0, mid=100.0, eligible=True)
    assert st.s_pos == 2.0


def test_lunch_carry_no_reset() -> None:
    st = CusumSessionState()
    st.step(2.0, k=0.5, h=4.0, mid=100.0, eligible=True)
    # lunch: no steps; PM continues
    st.step(1.0, k=0.5, h=4.0, mid=101.0, eligible=True)
    assert st.s_pos == max(0.0, 1.5 + 1.0 - 0.5)
