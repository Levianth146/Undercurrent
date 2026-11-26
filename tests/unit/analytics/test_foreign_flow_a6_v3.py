"""FORMULAS §A6 r19a10 — generic ACCUMULATION/DISTRIBUTION + ABSORPTION."""

from __future__ import annotations

from undercurrent.analytics.foreign_flow import (
    ACCUMULATION,
    AGGRESSIVE_ACCUMULATION,
    DISTRIBUTION,
    MIXED,
    STEALTH_ACCUMULATION,
    STEALTH_DISTRIBUTION,
    absorption_flag,
    classify,
)


def test_generic_accumulation_when_fshare_low() -> None:
    cls = classify(
        s_pos=20.0,
        s_neg=0.0,
        z_a=1.0,
        r_run=0.0,
        sigma_run=0.01,
        fshare_pct=0.3,
        h=4.0,
        stealth_c=1.0,
        fshare_min_pct=0.6,
        spike_z=3.5,
    )
    assert cls == ACCUMULATION


def test_stealth_when_fshare_ok() -> None:
    cls = classify(
        s_pos=20.0,
        s_neg=0.0,
        z_a=1.0,
        r_run=0.0,
        sigma_run=0.01,
        fshare_pct=0.7,
        h=4.0,
        stealth_c=1.0,
        fshare_min_pct=0.6,
        spike_z=3.5,
    )
    assert cls == STEALTH_ACCUMULATION


def test_aggressive_accum() -> None:
    cls = classify(
        s_pos=20.0,
        s_neg=0.0,
        z_a=1.0,
        r_run=0.05,
        sigma_run=0.01,
        fshare_pct=0.3,
        h=4.0,
        stealth_c=1.0,
        fshare_min_pct=0.6,
        spike_z=3.5,
    )
    assert cls == AGGRESSIVE_ACCUMULATION


def test_dist_generic_when_r_against() -> None:
    """S− dominates; R_run > 0 (price up while selling) → DISTRIBUTION + absorption."""
    cls = classify(
        s_pos=9.0,
        s_neg=74.0,
        z_a=6.0,
        r_run=0.00243,
        sigma_run=0.0017,
        fshare_pct=0.88,
        h=4.0,
        stealth_c=1.0,
        fshare_min_pct=0.6,
        spike_z=3.5,
    )
    assert cls == DISTRIBUTION
    assert absorption_flag(
        class_name=cls, r_run=0.00243, sigma_run=0.0017, stealth_c=1.0
    )


def test_mixed_only_without_dominance() -> None:
    cls = classify(
        s_pos=3.0,
        s_neg=3.0,
        z_a=1.0,
        r_run=0.0,
        sigma_run=0.01,
        fshare_pct=0.7,
        h=4.0,
        stealth_c=1.0,
        fshare_min_pct=0.6,
        spike_z=3.5,
    )
    assert cls is None or cls == MIXED


def test_absorption_accum_price_down() -> None:
    assert absorption_flag(
        class_name=STEALTH_ACCUMULATION,
        r_run=-0.05,
        sigma_run=0.01,
        stealth_c=1.0,
    )
    assert not absorption_flag(
        class_name=STEALTH_DISTRIBUTION,
        r_run=-0.05,
        sigma_run=0.01,
        stealth_c=1.0,
    )
