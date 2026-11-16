"""Baseline warm-up / insufficient flags (unit, no DB)."""

from __future__ import annotations

from undercurrent.analytics.stats import INSUFFICIENT_BASELINE
from undercurrent.bars.baseline import WARMUP_BASELINE, robust_z_with_baseline


def test_insufficient_n_min() -> None:
    rz, flags = robust_z_with_baseline(
        1.0, [1.0, 2.0], n_min=30, mad_scale=1.4826, iqr_scale=1.349
    )
    assert rz is None
    assert INSUFFICIENT_BASELINE in flags


def test_warmup_flag_constant() -> None:
    assert WARMUP_BASELINE == "WARMUP_BASELINE"
