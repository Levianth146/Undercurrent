"""FORMULAS §A4 — winsorized CUSUM."""

from __future__ import annotations

from undercurrent.analytics.foreign_flow import CusumSessionState
from undercurrent.analytics.stats import winsorize_z


def test_winsorize() -> None:
    assert winsorize_z(9.0, 5.0) == 5.0
    assert winsorize_z(-9.0, 5.0) == -5.0
    assert winsorize_z(1.0, 5.0) == 1.0


def test_cusum_clips_before_update() -> None:
    st = CusumSessionState()
    # raw z=100 would explode; clip=5 → S+ = max(0,0+5-0.5)=4.5
    st.step(100.0, k=0.5, h=4.0, mid=100.0, eligible=True, z_clip=5.0)
    assert st.s_pos == 4.5
