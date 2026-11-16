"""FORMULAS §A5 / §A9 — R_run, σ_run, SIGMA_FROM_DAILY."""

from __future__ import annotations

import math

import pytest

from undercurrent.analytics.foreign_flow import r_run_sigma, sigma_from_daily


def test_r_run_hand() -> None:
    # ln(110/100) = ln(1.1)
    r, sig = r_run_sigma(
        mid_now=110.0, mid_before_run=100.0, n_bars=4, sigma_1m=0.01
    )
    assert r == pytest.approx(math.log(1.1))
    assert sig == pytest.approx(0.01 * 2.0)


def test_sigma_from_daily() -> None:
    assert sigma_from_daily(0.225) == pytest.approx(0.225 / 15.0)
