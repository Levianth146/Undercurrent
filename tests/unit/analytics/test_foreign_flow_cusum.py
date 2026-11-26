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


def test_run_dnfv_sums_across_cusum_run() -> None:
    """ΣΔNFV from run start — not just the last bar (Method example A)."""
    st = CusumSessionState()
    # Cross into a run with large first bar, then quieter bars above h
    st.step(10.0, k=0.5, h=4.0, mid=100.0, eligible=True, dnfv=1e9)
    assert st.run_side == "pos"
    assert st.run_dnfv == 1e9
    assert st.run_bars == 1
    st.step(5.0, k=0.5, h=4.0, mid=100.0, eligible=True, dnfv=0.2e9)
    assert st.run_dnfv == 1.2e9
    assert st.run_dnfv != 0.2e9  # must not be last-bar only
    assert st.run_bars == 2


def test_run_bars_counts_below_h_until_alert() -> None:
    """Window minutes = run start → bar, including climb before S > h."""
    st = CusumSessionState()
    # Leave 0 with small z (S grows but stays ≤ h=4 for several bars)
    for i, z in enumerate((1.2, 1.2, 1.2, 1.2, 10.0), start=1):
        st.step(z, k=0.5, h=4.0, mid=100.0, eligible=True, dnfv=1e8)
        assert st.run_bars == i
    assert st.s_pos > 4.0
    assert st.run_dnfv == 5e8


def test_opposite_side_start_does_not_reset_labelled_run() -> None:
    """LPB-shaped: long S− run must keep bars/ΣΔNFV when S+ leaves 0 later."""
    st = CusumSessionState()
    # Build a long negative run (DIST)
    for _ in range(20):
        st.step(-3.0, k=0.5, h=4.0, mid=100.0, eligible=True, dnfv=-5e8)
    assert st.s_neg > 4.0
    neg_bars = st.neg_run_bars
    neg_dnfv = st.neg_run_dnfv
    assert neg_bars == 20
    assert neg_dnfv == -20 * 5e8
    # Quiet then a small positive tick (S+ leaves 0) — must NOT wipe S− window
    st.step(0.0, k=0.5, h=4.0, mid=100.0, eligible=True, dnfv=0.0)
    st.step(2.0, k=0.5, h=4.0, mid=100.0, eligible=True, dnfv=2.3e8)
    assert st.s_pos > 0.0
    assert st.pos_run_bars >= 1
    bars, dnfv, _ = st.labelled_run("neg")
    assert bars == neg_bars + 2  # continued through quiet + pos tick
    assert dnfv == neg_dnfv + 0.0 + 2.3e8
    # Dominant aliases may flip to pos; labelled neg stays long
    assert st.labelled_run("neg")[0] >= 20


def test_window_plausibility_vs_cusum_height() -> None:
    """Invariant: when S ≥ 5·h, labelled run cannot be a single bar."""
    st = CusumSessionState()
    h = 4.0
    k = 0.5
    # Climb with many small steps so S becomes large
    for _ in range(40):
        st.step(-2.0, k=k, h=h, mid=50.0, eligible=True, dnfv=-1e8)
    assert st.s_neg >= 5.0 * h
    bars, dnfv, _ = st.labelled_run("neg")
    assert bars >= 5, bars
    # Plausibility: minutes ≳ CUSUM / (typical |z|−k) scale — at least CUSUM/(h·k) ballpark
    min_plausible = max(3, int(st.s_neg / (h * max(k, 0.1))))
    assert bars >= min(min_plausible, 40), (bars, min_plausible, st.s_neg)
    assert abs(dnfv) >= abs(-1e8) * bars * 0.5  # not a one-bar amount
