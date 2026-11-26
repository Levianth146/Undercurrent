"""FORMULAS §A1–§A11 — Foreign Flow Radar pure functions (no DB, no wall clock)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from undercurrent.analytics.stats import (
    cusum_step,
    empirical_pct,
    mad,
    robust_z,
    winsorize_z,
)

# contracts/metrics.md
A_DNFV = "A.dnfv"
A_Z = "A.z"
A_CUSUM_POS = "A.cusum_pos"
A_CUSUM_NEG = "A.cusum_neg"
A_R_RUN = "A.r_run"
A_SIGMA_RUN = "A.sigma_run"
A_FSHARE_PCT = "A.fshare_pct"
A_RU = "A.ru"

METRIC_NAMES: tuple[str, ...] = (
    A_DNFV,
    A_Z,
    A_CUSUM_POS,
    A_CUSUM_NEG,
    A_R_RUN,
    A_SIGMA_RUN,
    A_FSHARE_PCT,
    A_RU,
)

MISSING_DATA_FLAGS = frozenset(
    {"FOREIGN_SEED", "PARTIAL", "FEED_GAP", "NO_DATA", "CUM_RESET"}
)

STEALTH_ACCUMULATION = "STEALTH_ACCUMULATION"
AGGRESSIVE_ACCUMULATION = "AGGRESSIVE_ACCUMULATION"
ACCUMULATION = "ACCUMULATION"
STEALTH_DISTRIBUTION = "STEALTH_DISTRIBUTION"
AGGRESSIVE_DISTRIBUTION = "AGGRESSIVE_DISTRIBUTION"
DISTRIBUTION = "DISTRIBUTION"
MIXED = "MIXED"
FLOW_SPIKE = "FLOW_SPIKE"

CLASSIFICATION_TYPES = frozenset(
    {
        STEALTH_ACCUMULATION,
        AGGRESSIVE_ACCUMULATION,
        ACCUMULATION,
        STEALTH_DISTRIBUTION,
        AGGRESSIVE_DISTRIBUTION,
        DISTRIBUTION,
    }
)
# MIXED = no dominant side — stored on the bar, never opens a directional alert.


def is_missing_data(quality_flags: Sequence[str] | None) -> bool:
    """FORMULAS §A9 — missing-data bars (not no_trade)."""
    if not quality_flags:
        return False
    return bool(MISSING_DATA_FLAGS.intersection(quality_flags))


def dnfv_from_bar(
    f_buy_val: float | None,
    f_sell_val: float | None,
    *,
    quality_flags: Sequence[str] | None = None,
    no_trade: bool = False,
) -> float | None:
    """FORMULAS §A1 / §A9 — ΔNFV from F003 bar foreign values only."""
    if is_missing_data(quality_flags):
        return None
    if no_trade or (quality_flags and "no_trade" in quality_flags):
        return 0.0
    if f_buy_val is None or f_sell_val is None:
        return None
    return float(f_buy_val) - float(f_sell_val)


def fshare(
    f_buy_val: float | None,
    f_sell_val: float | None,
    val_b: float | None,
    *,
    eps: float = 1e-12,
) -> float | None:
    """FORMULAS §A2 — foreign share of trading; None if val_b = 0."""
    if val_b is None or val_b == 0.0:
        return None
    if f_buy_val is None or f_sell_val is None:
        return None
    return (float(f_buy_val) + float(f_sell_val)) / (float(val_b) + eps)


def room_utilization(
    room_remaining: float | None,
    room_total: float | None,
) -> float | None:
    """FORMULAS §A7 — RU = 1 − remaining/total; None if total ≤ 0 or incomplete."""
    if room_remaining is None or room_total is None:
        return None
    if room_total <= 0:
        return None
    return 1.0 - float(room_remaining) / float(room_total)


def room_tight(ru: float | None, *, threshold: float) -> bool:
    """FORMULAS §A7 — ROOM_TIGHT when RU ≥ threshold."""
    return ru is not None and ru >= threshold


def za_day_nfv_finished(foreign_buy_val: float, foreign_sell_val: float) -> float:
    """FORMULAS §A8 finished session NFV_d from SSI daily."""
    return float(foreign_buy_val) - float(foreign_sell_val)


def provisional_nfv_d(
    eligible_dnfv_sum: float,
    *,
    seed_buy_vol: float,
    seed_sell_vol: float,
    vwap_first: float,
) -> tuple[float, str]:
    """FORMULAS §A8 provisional NFV_d = ΣΔNFV + Seed_d."""
    seed = (float(seed_buy_vol) - float(seed_sell_vol)) * float(vwap_first)
    return eligible_dnfv_sum + seed, "PROVISIONAL"


def sigma_from_daily(sigma_d: float, *, bars_per_day: float = 225.0) -> float:
    """FORMULAS §A9 — σ_1m fallback σ_d/√225."""
    return float(sigma_d) / math.sqrt(bars_per_day)


def absorption_flag(
    *,
    class_name: str | None,
    r_run: float | None,
    sigma_run: float | None,
    stealth_c: float,
) -> bool:
    """FORMULAS §A6 — price moves against the dominant flow."""
    if class_name is None or r_run is None or sigma_run is None:
        return False
    thr = stealth_c * sigma_run
    if class_name in (
        STEALTH_ACCUMULATION,
        AGGRESSIVE_ACCUMULATION,
        ACCUMULATION,
    ):
        return r_run < -thr
    if class_name in (
        STEALTH_DISTRIBUTION,
        AGGRESSIVE_DISTRIBUTION,
        DISTRIBUTION,
    ):
        return r_run > thr
    return False


def classify(
    *,
    s_pos: float,
    s_neg: float,
    z_a: float | None,
    r_run: float | None,
    sigma_run: float | None,
    fshare_pct: float | None,
    h: float,
    stealth_c: float,
    fshare_min_pct: float,
    spike_z: float,
) -> str | None:
    """FORMULAS §A6 — dominance + sub-class (STEALTH/AGGRESSIVE/generic); MIXED if none."""
    accum_dom = s_pos > h and s_pos >= s_neg
    dist_dom = s_neg > h and s_neg > s_pos
    if accum_dom:
        if r_run is not None and sigma_run is not None:
            thr = stealth_c * sigma_run
            if abs(r_run) <= thr and fshare_pct is not None and fshare_pct >= fshare_min_pct:
                return STEALTH_ACCUMULATION
            if r_run > thr:
                return AGGRESSIVE_ACCUMULATION
        return ACCUMULATION
    if dist_dom:
        if r_run is not None and sigma_run is not None:
            thr = stealth_c * sigma_run
            if abs(r_run) <= thr and fshare_pct is not None and fshare_pct >= fshare_min_pct:
                return STEALTH_DISTRIBUTION
            if r_run < -thr:
                return AGGRESSIVE_DISTRIBUTION
        return DISTRIBUTION
    # No dominant side
    if s_pos > h and s_neg > h:
        return MIXED
    if z_a is not None and abs(z_a) >= spike_z:
        return FLOW_SPIKE
    return None


def _rank_tier(cls: str | None) -> int:
    """FORMULAS §A11 — STEALTH → AGGRESSIVE → generic → MIXED/none."""
    if cls in (STEALTH_ACCUMULATION, STEALTH_DISTRIBUTION):
        return 1
    if cls in (AGGRESSIVE_ACCUMULATION, AGGRESSIVE_DISTRIBUTION):
        return 2
    if cls in (ACCUMULATION, DISTRIBUTION):
        return 3
    return 4


def _labelled_s(cls: str | None, s_pos: float, s_neg: float) -> float:
    if cls in (STEALTH_ACCUMULATION, AGGRESSIVE_ACCUMULATION, ACCUMULATION):
        return float(s_pos)
    if cls in (STEALTH_DISTRIBUTION, AGGRESSIVE_DISTRIBUTION, DISTRIBUTION):
        return float(s_neg)
    return max(float(s_pos), float(s_neg))


@dataclass(frozen=True, slots=True)
class RankRow:
    symbol: str
    class_name: str | None
    s_pos: float
    s_neg: float
    z_a: float | None
    warmup_or_degraded: bool = False


def rank_equities(rows: Sequence[RankRow]) -> list[RankRow]:
    """FORMULAS §A11 — tiered ranking by labelled-side CUSUM within tier."""

    def key(r: RankRow) -> tuple[int, int, float, float, str]:
        tier = _rank_tier(r.class_name)
        degraded = 1 if r.warmup_or_degraded else 0
        labelled = _labelled_s(r.class_name, r.s_pos, r.s_neg)
        za = abs(r.z_a) if r.z_a is not None else -1.0
        return (tier, degraded, -labelled, -za, r.symbol)

    return sorted(rows, key=key)


@dataclass
class CusumSessionState:
    """FORMULAS §A4 / §A9 — per-symbol CUSUM; reset at session start; lunch carry.

    Each side tracks its own run from the last bar where that side was 0
    (true run start). Opposite-side ticks must not reset the labelled window.
    """

    s_pos: float = 0.0
    s_neg: float = 0.0
    # Per-side run (S leaves 0 → returns to 0)
    pos_run_bars: int = 0
    neg_run_bars: int = 0
    pos_run_dnfv: float = 0.0
    neg_run_dnfv: float = 0.0
    pos_mid_before: float | None = None
    neg_mid_before: float | None = None
    # Dominant-side aliases (R_run / callers that don't pick a label)
    run_side: str | None = None  # 'pos' | 'neg' | None
    run_start_mid: float | None = None
    run_bars: int = 0
    mid_before_run: float | None = None
    run_dnfv: float = 0.0

    def _sync_dominant(self) -> None:
        if self.s_pos > 0.0 and self.s_pos >= self.s_neg:
            self.run_side = "pos"
            self.run_bars = self.pos_run_bars
            self.run_dnfv = self.pos_run_dnfv
            self.mid_before_run = self.pos_mid_before
            self.run_start_mid = self.pos_mid_before
        elif self.s_neg > 0.0:
            self.run_side = "neg"
            self.run_bars = self.neg_run_bars
            self.run_dnfv = self.neg_run_dnfv
            self.mid_before_run = self.neg_mid_before
            self.run_start_mid = self.neg_mid_before
        else:
            self.run_side = None
            self.run_bars = 0
            self.run_dnfv = 0.0
            self.mid_before_run = None
            self.run_start_mid = None

    def labelled_run(self, side: str | None) -> tuple[int, float, float | None]:
        """Return (bars, ΣΔNFV, mid_before) for ``pos`` / ``neg``; else dominant."""
        if side == "pos":
            return self.pos_run_bars, self.pos_run_dnfv, self.pos_mid_before
        if side == "neg":
            return self.neg_run_bars, self.neg_run_dnfv, self.neg_mid_before
        return self.run_bars, self.run_dnfv, self.mid_before_run

    def step(
        self,
        z: float | None,
        *,
        k: float,
        h: float,
        mid: float | None,
        eligible: bool,
        z_clip: float = 5.0,
        dnfv: float | None = None,
    ) -> tuple[float, float]:
        """FORMULAS §A4 — winsorize z at ±z_clip before CUSUM (Hawkins & Olwell)."""
        del h  # threshold used by callers; run length is independent of h
        if not eligible or z is None:
            return self.s_pos, self.s_neg
        prev_pos, prev_neg = self.s_pos, self.s_neg
        z_w = winsorize_z(z, z_clip)
        self.s_pos, self.s_neg = cusum_step(self.s_pos, self.s_neg, z_w, k=k)
        d = float(dnfv) if dnfv is not None else None

        # S+ run: start when leaving 0; clear when back at 0
        if self.s_pos == 0.0:
            self.pos_run_bars = 0
            self.pos_run_dnfv = 0.0
            self.pos_mid_before = None
        elif prev_pos == 0.0:
            self.pos_run_bars = 1
            self.pos_run_dnfv = float(d or 0.0)
            self.pos_mid_before = mid
        else:
            self.pos_run_bars += 1
            if d is not None:
                self.pos_run_dnfv += d

        # S− run — independent of S+
        if self.s_neg == 0.0:
            self.neg_run_bars = 0
            self.neg_run_dnfv = 0.0
            self.neg_mid_before = None
        elif prev_neg == 0.0:
            self.neg_run_bars = 1
            self.neg_run_dnfv = float(d or 0.0)
            self.neg_mid_before = mid
        else:
            self.neg_run_bars += 1
            if d is not None:
                self.neg_run_dnfv += d

        self._sync_dominant()
        return self.s_pos, self.s_neg


def r_run_sigma(
    *,
    mid_now: float | None,
    mid_before_run: float | None,
    n_bars: int,
    sigma_1m: float | None,
) -> tuple[float | None, float | None]:
    """FORMULAS §A5 — R_run = ln(mid_b / mid_{b0−1}); σ_run = σ_1m · √n."""
    if (
        mid_now is None
        or mid_before_run is None
        or mid_before_run <= 0
        or mid_now <= 0
        or n_bars <= 0
    ):
        return None, None
    r = math.log(mid_now / mid_before_run)
    if sigma_1m is None:
        return r, None
    return r, float(sigma_1m) * math.sqrt(float(n_bars))


def compute_za(
    dnfv: float,
    baseline: Sequence[float],
    *,
    n_min: int,
    mad_scale: float,
    iqr_scale: float,
    eps: float = 1e-12,
    s_floor_vnd: float | None = None,
) -> tuple[float | None, str | None]:
    """FORMULAS §A3 — zA via robust_z with optional VND scale floor."""
    return robust_z(
        dnfv,
        baseline,
        n_min=n_min,
        mad_scale=mad_scale,
        iqr_scale=iqr_scale,
        eps=eps,
        s_floor=s_floor_vnd,
    )


def fshare_percentile(fshare_b: float | None, sample: Sequence[float]) -> float | None:
    if fshare_b is None or not sample:
        return None
    return empirical_pct(fshare_b, sample)


def sigma_1m_from_returns(
    log_returns: Sequence[float],
    *,
    mad_scale: float,
) -> float | None:
    """Robust σ_1m = mad_scale · MAD of 1m log mid returns."""
    if len(log_returns) < 2:
        return None
    return mad_scale * mad(list(log_returns))


@dataclass
class BarMetricResult:
    dnfv: float | None
    z_a: float | None
    s_pos: float
    s_neg: float
    r_run: float | None
    sigma_run: float | None
    fshare: float | None
    fshare_pct: float | None
    ru: float | None
    class_name: str | None
    quality_flags: list[str] = field(default_factory=list)
    warmup: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def metric_rows(
        self,
        *,
        ts: Any,
        symbol: str,
        session_date: Any,
        config_hash: str,
    ) -> list[dict[str, Any]]:
        pairs: list[tuple[str, float | None]] = [
            (A_DNFV, self.dnfv),
            (A_Z, self.z_a),
            (A_CUSUM_POS, self.s_pos),
            (A_CUSUM_NEG, self.s_neg),
            (A_R_RUN, self.r_run),
            (A_SIGMA_RUN, self.sigma_run),
            (A_FSHARE_PCT, self.fshare_pct),
            (A_RU, self.ru),
        ]
        details = {
            **self.details,
            "quality_flags": self.quality_flags,
            "warmup": self.warmup,
            "class": self.class_name,
        }
        return [
            {
                "ts": ts,
                "symbol": symbol,
                "name": name,
                "value": value,
                "session_date": session_date,
                "config_hash": config_hash,
                "details": details,
            }
            for name, value in pairs
        ]
