"""FORMULAS §0.5 — hand-computed robust stats fixtures."""

from __future__ import annotations

import pytest

from undercurrent.analytics.stats import (
    DEGENERATE_BASELINE,
    INSUFFICIENT_BASELINE,
    cusum_step,
    empirical_pct,
    ewma_step,
    mad,
    median,
    robust_z,
)

# Hand fixture: S = [1, 2, 3, 4, 5]
# median = 3; deviations = [2,1,0,1,2]; MAD = 1
# rz(6) = (6-3)/(1.4826*1) = 3/1.4826 ≈ 2.02347
S = [1.0, 2.0, 3.0, 4.0, 5.0]


def test_median_odd_even() -> None:
    assert median([1.0, 3.0, 2.0]) == 2.0
    assert median([1.0, 2.0, 3.0, 4.0]) == 2.5


def test_mad_hand() -> None:
    assert mad(S) == 1.0


def test_robust_z_hand() -> None:
    # (6 - 3) / (1.4826 * 1) 
    rz, flag = robust_z(6.0, S, n_min=5, mad_scale=1.4826, iqr_scale=1.349, eps=1e-12)
    assert flag is None
    assert rz is not None
    assert rz == pytest.approx(3.0 / 1.4826, rel=1e-9)


def test_robust_z_mad0_iqr_fallback() -> None:
    # All equal: MAD=0 and IQR=0 → DEGENERATE (never ÷ε)
    base = [2.0, 2.0, 2.0, 2.0]
    rz, flag = robust_z(2.0, base, n_min=4, mad_scale=1.4826, iqr_scale=1.349, eps=1e-12)
    assert rz is None
    assert flag == DEGENERATE_BASELINE


def test_robust_z_scale_floor() -> None:
    # MAD=1 → mad_term=1.4826; floor=10 → scale=10
    rz, flag = robust_z(
        6.0, S, n_min=5, mad_scale=1.4826, iqr_scale=1.349, eps=1e-12, s_floor=10.0
    )
    assert flag is None
    assert rz == pytest.approx(3.0 / 10.0, rel=1e-9)


def test_robust_z_insufficient() -> None:
    rz, flag = robust_z(1.0, [1.0, 2.0], n_min=30, mad_scale=1.4826, iqr_scale=1.349, eps=1e-12)
    assert rz is None
    assert flag == INSUFFICIENT_BASELINE


def test_empirical_pct_hand() -> None:
    # S=[1,2,3,4,5], x=3 → #{s<3}=2, #{s=3}=1 → (2+0.5)/5 = 0.5
    assert empirical_pct(3.0, S) == pytest.approx(0.5)
    # x=0 → 0; x=6 → 1
    assert empirical_pct(0.0, S) == pytest.approx(0.0)
    assert empirical_pct(6.0, S) == pytest.approx(1.0)


def test_cusum_step_hand() -> None:
    # S+=max(0,0+1.0-0.5)=0.5; S-=max(0,0-1.0-0.5)=0
    sp, sn = cusum_step(0.0, 0.0, 1.0, k=0.5)
    assert sp == pytest.approx(0.5)
    assert sn == pytest.approx(0.0)
    sp2, sn2 = cusum_step(sp, sn, -2.0, k=0.5)
    # S+=max(0,0.5-2-0.5)=0; S-=max(0,0-(-2)-0.5)=1.5
    assert sp2 == pytest.approx(0.0)
    assert sn2 == pytest.approx(1.5)


def test_ewma_step() -> None:
    # μ = 0.3*10 + 0.7*0 = 3
    assert ewma_step(0.0, 10.0, lam=0.3) == pytest.approx(3.0)
