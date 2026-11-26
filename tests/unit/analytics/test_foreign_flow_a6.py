"""FORMULAS §A6 — table-driven classify boundaries."""

from __future__ import annotations

import pytest

from undercurrent.analytics.foreign_flow import (
    ACCUMULATION,
    AGGRESSIVE_ACCUMULATION,
    AGGRESSIVE_DISTRIBUTION,
    DISTRIBUTION,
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
        # stealth blocked: fshare_pct missing → generic ACCUMULATION (dominant side)
        (
            dict(
                s_pos=4.1,
                s_neg=0.0,
                z_a=1.0,
                r_run=0.005,
                sigma_run=0.01,
                fshare_pct=None,
            ),
            ACCUMULATION,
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
        # Dominance: S− ≫ S+ with price up → DISTRIBUTION (+ ABSORPTION flag)
        (
            dict(
                s_pos=8.07,
                s_neg=73.54,
                z_a=-2.0,
                r_run=0.02,
                sigma_run=0.01,
                fshare_pct=0.7,
            ),
            DISTRIBUTION,
        ),
        # Dominance: S− ≫ S+, price down → AGGRESSIVE_DIST (not ACCUM)
        (
            dict(
                s_pos=8.07,
                s_neg=73.54,
                z_a=-2.0,
                r_run=-0.02,
                sigma_run=0.01,
                fshare_pct=0.7,
            ),
            AGGRESSIVE_DISTRIBUTION,
        ),
        # Both > h but S+ dominates + stealth → STEALTH_ACCUM
        (
            dict(
                s_pos=10.0,
                s_neg=5.0,
                z_a=1.0,
                r_run=0.005,
                sigma_run=0.01,
                fshare_pct=0.7,
            ),
            STEALTH_ACCUMULATION,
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


def test_vpb_like_dist_with_absorption() -> None:
    """VPB 2026-11-19 ~14:24: S− dominates → DISTRIBUTION (ABSORPTION when R_run up)."""
    from undercurrent.analytics.foreign_flow import absorption_flag

    cls = classify(
        s_pos=8.07,
        s_neg=73.54,
        z_a=1.0,
        r_run=0.011,
        sigma_run=0.01,
        fshare_pct=0.7,
        h=H,
        stealth_c=C,
        fshare_min_pct=FMIN,
        spike_z=SPIKE,
    )
    assert cls == DISTRIBUTION
    assert absorption_flag(
        class_name=cls, r_run=0.011, sigma_run=0.01, stealth_c=C
    )
