"""Property invariants for FORMULAS §0.5 stats."""

from __future__ import annotations

import math

from hypothesis import given, settings
from hypothesis import strategies as st

from undercurrent.analytics.stats import empirical_pct, mad, median, robust_z

_floats = st.floats(allow_nan=False, allow_infinity=False, min_value=-1e3, max_value=1e3)
_floats_wide = st.floats(
    allow_nan=False, allow_infinity=False, min_value=-1e6, max_value=1e6
)


@given(st.lists(_floats_wide, min_size=1, max_size=40))
@settings(max_examples=50)
def test_median_in_range(xs: list[float]) -> None:
    m = median(xs)
    assert min(xs) <= m <= max(xs)


@given(st.lists(_floats, min_size=1, max_size=40))
@settings(max_examples=40)
def test_mad_nonneg(xs: list[float]) -> None:
    assert mad(xs) >= 0.0


@given(_floats, st.lists(_floats, min_size=5, max_size=40))
@settings(max_examples=40)
def test_pct_in_unit_interval(x: float, s: list[float]) -> None:
    p = empirical_pct(x, s)
    assert 0.0 <= p <= 1.0


@given(_floats, st.lists(_floats, min_size=30, max_size=60))
@settings(max_examples=30)
def test_robust_z_finite_or_flagged(x: float, s: list[float]) -> None:
    rz, flag = robust_z(x, s, n_min=30, mad_scale=1.4826, iqr_scale=1.349, eps=1e-12)
    if rz is not None:
        assert flag is None
        assert math.isfinite(rz)
        assert abs(rz) < 1e12
    else:
        assert flag is not None
