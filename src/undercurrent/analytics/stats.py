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
    s_floor: float | None = None,
) -> tuple[float | None, str | None]:
    """FORMULAS §0.5 / §A3 robust z. Returns (value, flag).

    When MAD and IQR are both 0 → None + DEGENERATE_BASELINE (never ÷ε).
    With ``s_floor`` (e.g. VND floor for ΔNFV): scale = max(1.4826·MAD, IQR/1.349, s_floor)
    when at least one of MAD/IQR is positive.
    """
    if len(sample) < n_min:
        return None, INSUFFICIENT_BASELINE
    m = median(sample)
    mad_v = mad(sample)
    iqr_v = _iqr(sample)
    mad_term = mad_scale * mad_v
    iqr_term = (iqr_v / iqr_scale) if iqr_v > 0.0 else 0.0

    if mad_v == 0.0 and iqr_v == 0.0:
        return None, DEGENERATE_BASELINE

    floor = float(s_floor) if s_floor is not None and s_floor > 0.0 else 0.0
    scale = max(mad_term, iqr_term, floor)
    if scale <= 0.0:
        # legacy eps path only when no floor requested
        scale = eps
        if scale <= 0.0:
            return None, DEGENERATE_BASELINE
    return (x - m) / scale, None


def empirical_pct(x: float, sample: Sequence[float]) -> float:
    """FORMULAS §0.5: (#{s < x} + 0.5·#{s = x}) / |S|."""
    if not sample:
        msg = "empirical_pct of empty sequence"
        raise ValueError(msg)
    n = len(sample)
    lt = sum(1 for s in sample if s < x)
    eq = sum(1 for s in sample if s == x)
    return (lt + 0.5 * eq) / n


def winsorize_z(z: float, z_clip: float) -> float:
    """FORMULAS §A4 — clip z before CUSUM (Hawkins & Olwell 1998)."""
    if z_clip <= 0:
        return z
    if z > z_clip:
        return z_clip
    if z < -z_clip:
        return -z_clip
    return z


def cusum_step(s_pos: float, s_neg: float, z: float, *, k: float) -> tuple[float, float]:
    """FORMULAS §0.5 one CUSUM step (reset at session start is caller duty)."""
    sp = max(0.0, s_pos + z - k)
    sn = max(0.0, s_neg - z - k)
    return sp, sn


def ewma_step(prev: float, x: float, *, lam: float) -> float:
    """FORMULAS §0.5 EWMA (display only): μ = λx + (1−λ)μ_prev."""
    return lam * x + (1.0 - lam) * prev
