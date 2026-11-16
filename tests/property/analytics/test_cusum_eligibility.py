"""Property: CUSUM updates only on eligible bars."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from undercurrent.analytics.foreign_flow import CusumSessionState


@given(z=st.floats(min_value=-10, max_value=10, allow_nan=False, allow_infinity=False))
def test_ineligible_preserves_state(z: float) -> None:
    st_ = CusumSessionState(s_pos=1.0, s_neg=0.5)
    st_.step(z, k=0.5, h=4.0, mid=100.0, eligible=False)
    assert st_.s_pos == 1.0 and st_.s_neg == 0.5
