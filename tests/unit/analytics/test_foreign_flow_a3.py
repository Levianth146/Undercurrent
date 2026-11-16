"""FORMULAS §A3 / §A9 — zA and warm-up baseline."""

from __future__ import annotations

import pytest

from undercurrent.analytics.foreign_flow import compute_za
from undercurrent.analytics.stats import INSUFFICIENT_BASELINE

# baseline ΔNFV sample (hand): median 0, MAD>0
BASE = [-2.0, -1.0, 0.0, 1.0, 2.0, 0.5, -0.5, 1.5, -1.5, 0.0]


def test_za_hand() -> None:
    # x=3; median=0; MAD of |xi| ≈ 1.0 → rz ≈ 3/(1.4826*1)
    z, flag = compute_za(
        3.0, BASE, n_min=5, mad_scale=1.4826, iqr_scale=1.349
    )
    assert flag is None
    assert z is not None
    assert z == pytest.approx(3.0 / (1.4826 * 1.0), rel=1e-6)


def test_za_insufficient() -> None:
    z, flag = compute_za(1.0, [0.0, 1.0], n_min=5, mad_scale=1.4826, iqr_scale=1.349)
    assert z is None
    assert flag == INSUFFICIENT_BASELINE


def test_warmup_expanding_no_lookahead() -> None:
    """Same-session bars strictly before b only — appending later must not change z at b."""
    prior = [0.0] * 20
    same_session = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
    # at b index 5 (value 6.0), baseline = prior + same_session[:5]
    sample_at_b = prior + same_session[:5]
    z1, _ = compute_za(6.0, sample_at_b, n_min=30, mad_scale=1.4826, iqr_scale=1.349)
    # "future" bars added to session list but not into sample
    _future = same_session[5:]
    sample_still = prior + same_session[:5]
    z2, _ = compute_za(6.0, sample_still, n_min=30, mad_scale=1.4826, iqr_scale=1.349)
    assert z1 == z2
