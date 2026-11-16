"""FORMULAS §A6 — table-driven classify boundaries."""

from __future__ import annotations

import pytest

from undercurrent.analytics.foreign_flow import (
    AGGRESSIVE_ACCUMULATION,
    AGGRESSIVE_DISTRIBUTION,
    FLOW_SPIKE,
    STEALTH_ACCUMULATION,
    STEALTH_DISTRIBUTION,
    classify,
)

H = 4.0
C = 1.0
FMIN = 0.6
SPIKE = 3.5


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        # STEALTH_ACCUM: S+>h, |R|<=cσ, fshare_pct>=0.6
        (
            dict(
                s_pos=4.1,
                s_neg=0.0,
                z_a=1.0,
                r_run=0.005,
                sigma_run=0.01,
                fshare_pct=0.7,
            ),
            STEALTH_ACCUMULATION,
        ),
        # boundary: |R| just above cσ → AGGRESSIVE
        (
            dict(
                s_pos=4.1,
                s_neg=0.0,
                z_a=1.0,
                r_run=0.011,
                sigma_run=0.01,
                fshare_pct=0.7,
            ),
            AGGRESSIVE_ACCUMULATION,
        ),
        # stealth blocked: fshare_pct missing
        (
            dict(
                s_pos=4.1,
                s_neg=0.0,
                z_a=1.0,
                r_run=0.005,
                sigma_run=0.01,
                fshare_pct=None,
            ),
            None,
        ),
        # STEALTH_DIST
        (
            dict(
                s_pos=0.0,
                s_neg=4.1,
                z_a=-1.0,
                r_run=-0.005,
                sigma_run=0.01,
                fshare_pct=0.7,
            ),
            STEALTH_DISTRIBUTION,
        ),
        # AGGRESSIVE_DIST
        (
            dict(
                s_pos=0.0,
                s_neg=4.1,
                z_a=-1.0,
                r_run=-0.02,
                sigma_run=0.01,
                fshare_pct=0.7,
            ),
            AGGRESSIVE_DISTRIBUTION,
        ),
        # FLOW_SPIKE without run
        (
            dict(
                s_pos=0.0,
                s_neg=0.0,
                z_a=3.6,
                r_run=None,
                sigma_run=None,
                fshare_pct=None,
            ),
            FLOW_SPIKE,
        ),
        # |z| just below spike
        (
            dict(
                s_pos=0.0,
                s_neg=0.0,
                z_a=3.4,
                r_run=None,
                sigma_run=None,
                fshare_pct=None,
            ),
            None,
        ),
        # S+ at boundary h — not > h
        (
            dict(
                s_pos=4.0,
                s_neg=0.0,
                z_a=1.0,
                r_run=0.005,
                sigma_run=0.01,
                fshare_pct=0.7,
            ),
            None,
        ),
    ],
)
def test_classify_table(kwargs: dict, expected: str | None) -> None:
    got = classify(
        **kwargs,
        h=H,
        stealth_c=C,
        fshare_min_pct=FMIN,
        spike_z=SPIKE,
    )
    assert got == expected
