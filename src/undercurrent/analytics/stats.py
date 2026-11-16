"""FORMULAS §0.5 — pure robust statistics (no DB, no wall clock)."""

from __future__ import annotations

from collections.abc import Sequence

DEGENERATE_BASELINE = "DEGENERATE_BASELINE"
INSUFFICIENT_BASELINE = "INSUFFICIENT_BASELINE"


def median(xs: Sequence[float]) -> float:
    if not xs:
        msg = "median of empty sequence"
        raise ValueError(msg)
    s = sorted(xs)
    n = len(s)
    mid = n // 2
    if n % 2:
        return float(s[mid])
    return (float(s[mid - 1]) + float(s[mid])) / 2.0


def mad(xs: Sequence[float]) -> float:
    """Median absolute deviation from the median."""
    m = median(xs)
    return median([abs(x - m) for x in xs])


def _iqr(xs: Sequence[float]) -> float:
    s = sorted(xs)
    n = len(s)
    if n < 2:
        return 0.0
    # Tukey hinges via percentile positions at 25/75 of sorted sample
    def _at(p: float) -> float:
        idx = p * (n - 1)
        lo = int(idx)
        hi = min(lo + 1, n - 1)
        frac = idx - lo
        return float(s[lo]) * (1.0 - frac) + float(s[hi]) * frac

    return _at(0.75) - _at(0.25)


def robust_z(
    x: float,
    sample: Sequence[float],
    *,
    n_min: int,
    mad_scale: float,
    iqr_scale: float,
    eps: float,
) -> tuple[float | None, str | None]:
    """FORMULAS §0.5 robust z. Returns (value, flag)."""
    if len(sample) < n_min:
        return None, INSUFFICIENT_BASELINE
    m = median(sample)
    mad_v = mad(sample)
    denom = mad_scale * mad_v + eps
    if mad_v == 0.0:
        iqr_v = _iqr(sample)
        denom = iqr_v / iqr_scale + eps
        if iqr_v == 0.0:
            return None, DEGENERATE_BASELINE
    return (x - m) / denom, None


def empirical_pct(x: float, sample: Sequence[float]) -> float:
    """FORMULAS §0.5: (#{s < x} + 0.5·#{s = x}) / |S|."""
    if not sample:
        msg = "empirical_pct of empty sample"
        raise ValueError(msg)
    n = len(sample)
    lt = sum(1 for s in sample if s < x)
    eq = sum(1 for s in sample if s == x)
    return (lt + 0.5 * eq) / n


def cusum_step(s_pos: float, s_neg: float, z: float, *, k: float) -> tuple[float, float]:
    """FORMULAS §0.5 one CUSUM step (reset at session start is caller duty)."""
    sp = max(0.0, s_pos + z - k)
    sn = max(0.0, s_neg - z - k)
    return sp, sn


def ewma_step(prev: float, x: float, *, lam: float) -> float:
    """FORMULAS §0.5 EWMA (display only): μ = λx + (1−λ)μ_prev."""
    return lam * x + (1.0 - lam) * prev
