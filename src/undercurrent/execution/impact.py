"""FORMULAS §C1–§C5 — lot, walk_book, sqrt impact, band, schedule, EV(slot)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from statistics import median
from typing import Literal

LOT = 100
CONT_SLOTS = 225  # flat EV(slot) = ADV20 / 225 per FORMULAS §C


@dataclass(frozen=True, slots=True)
class BookLevel:
    px: Decimal
    qty: int


@dataclass(frozen=True, slots=True)
class WalkResult:
    Q_vis: int
    pct_vis: float
    VWAP_vis: Decimal | None
    cost_vis_bps: float | None
    fillable_inside_band: float
    # (price, qty_taken, qty_visible_at_level)
    levels_used: list[tuple[Decimal, int, int]]


@dataclass(frozen=True, slots=True)
class ImpactResult:
    impact_bps: tuple[float, float]
    cost_vnd: tuple[Decimal, Decimal]
    p_hat: Decimal
    band_breach_likely: bool
    fillable_inside_band: float


@dataclass(frozen=True, slots=True)
class ScheduleResult:
    minutes: int | None
    days: float | None
    flags: list[str]


@dataclass(frozen=True, slots=True)
class EvProfile:
    """Per-slot expected volume in shares."""

    by_slot: dict[int, float]
    flat_profile: bool
    n_sessions: int


def lot_round_quantity(
    *,
    side: Literal["BUY", "SELL"],
    notional_vnd: Decimal | None,
    quantity: int | None,
    p_ref: Decimal,
    lot: int = LOT,
) -> int:
    """FORMULAS §C1 — Q from notional or pass-through quantity (already lot-checked)."""
    if quantity is not None:
        return int(quantity)
    assert notional_vnd is not None
    if p_ref <= 0:
        return 0
    raw = notional_vnd / (p_ref * Decimal(lot))
    return int(math.floor(float(raw))) * lot


def walk_book(
    *,
    side: Literal["BUY", "SELL"],
    Q: int,
    levels: Sequence[BookLevel],
    mid: Decimal,
    limit_px: Decimal | None,
    ceil_px: Decimal | None,
    floor_px: Decimal | None,
) -> WalkResult:
    """FORMULAS §C2 — visible L1–L3 walk; stop at limit or band."""
    s = 1 if side == "BUY" else -1
    q_rem = Q
    filled = 0
    notional = Decimal(0)
    used: list[tuple[Decimal, int, int]] = []
    for lvl in levels[:3]:
        if q_rem <= 0:
            break
        px = lvl.px
        if limit_px is not None:
            if side == "BUY" and px > limit_px:
                break
            if side == "SELL" and px < limit_px:
                break
        if side == "BUY" and ceil_px is not None and px > ceil_px:
            break
        if side == "SELL" and floor_px is not None and px < floor_px:
            break
        if lvl.qty <= 0:
            continue
        take = min(q_rem, lvl.qty)
        filled += take
        notional += px * take
        used.append((px, take, int(lvl.qty)))
        q_rem -= take

    pct = (filled / Q) if Q > 0 else 0.0
    vwap: Decimal | None = None
    cost_bps: float | None = None
    if filled > 0 and mid > 0:
        vwap = notional / Decimal(filled)
        cost_bps = float(s) * float((vwap - mid) / mid) * 1e4
    # fraction of Q fillable inside band = Q_vis/Q when walk already stops at band
    fillable = pct
    return WalkResult(
        Q_vis=filled,
        pct_vis=pct,
        VWAP_vis=vwap,
        cost_vis_bps=cost_bps,
        fillable_inside_band=fillable,
        levels_used=used,
    )


def sqrt_impact(
    *,
    Q: int,
    mid: Decimal,
    spread_bps: float,
    sigma_d: float,
    adv20_shares: float,
    kappa: tuple[float, float] = (0.5, 1.0),
    side: Literal["BUY", "SELL"] = "BUY",
    ceil_px: Decimal | None = None,
    floor_px: Decimal | None = None,
    fillable_inside_band: float = 1.0,
) -> ImpactResult:
    """FORMULAS §C3–§C4 — square-root impact range + band breach flag."""
    if adv20_shares <= 0 or Q <= 0 or mid <= 0:
        lo = hi = 0.5 * spread_bps
    else:
        base = math.sqrt(Q / adv20_shares) * sigma_d * 1e4
        lo = 0.5 * spread_bps + kappa[0] * base
        hi = 0.5 * spread_bps + kappa[1] * base
    s = 1 if side == "BUY" else -1
    cost_lo = Decimal(str(lo / 1e4)) * Decimal(Q) * mid
    cost_hi = Decimal(str(hi / 1e4)) * Decimal(Q) * mid
    p_hat = mid * (Decimal(1) + Decimal(s) * Decimal(str(hi)) / Decimal(10000))
    breach = False
    if side == "BUY" and ceil_px is not None and p_hat > ceil_px:
        breach = True
    if side == "SELL" and floor_px is not None and p_hat < floor_px:
        breach = True
    return ImpactResult(
        impact_bps=(lo, hi),
        cost_vnd=(cost_lo, cost_hi),
        p_hat=p_hat,
        band_breach_likely=breach,
        fillable_inside_band=fillable_inside_band,
    )


def build_ev_profile(
    *,
    prior_session_slot_vols: dict[int, list[float]],
    n_prior_sessions: int,
    adv20_shares: float,
    n_slots: int = CONT_SLOTS,
    min_sessions: int = 5,
) -> EvProfile:
    """FORMULAS §C / §0.6 — median vol per slot if ≥5 sessions else flat ADV20/225."""
    if n_prior_sessions >= min_sessions and prior_session_slot_vols:
        by_slot: dict[int, float] = {}
        for slot, samples in prior_session_slot_vols.items():
            if samples:
                by_slot[slot] = float(median(samples))
        return EvProfile(by_slot=by_slot, flat_profile=False, n_sessions=n_prior_sessions)
    flat = (adv20_shares / float(n_slots)) if adv20_shares > 0 else 0.0
    by_slot = {s: flat for s in range(n_slots)}
    return EvProfile(by_slot=by_slot, flat_profile=True, n_sessions=n_prior_sessions)


def schedule(
    *,
    Q: int,
    rho: float,
    ev: EvProfile,
    start_slot: int,
    remaining_slots: int | None = None,
    adv20_shares: float,
) -> ScheduleResult:
    """FORMULAS §C5 — minutes at ρ·EV or MULTI_DAY days."""
    flags: list[str] = []
    if ev.flat_profile:
        flags.append("FLAT_PROFILE")
    if Q <= 0:
        return ScheduleResult(minutes=0, days=None, flags=flags)

    slots = remaining_slots if remaining_slots is not None else max(0, CONT_SLOTS - start_slot)
    cap = 0.0
    minutes = None
    for j in range(slots):
        slot = start_slot + j
        ev_s = ev.by_slot.get(slot)
        if ev_s is None:
            # wrap / missing → use flat mean of profile values
            vals = list(ev.by_slot.values())
            ev_s = (sum(vals) / len(vals)) if vals else 0.0
        cap += rho * float(ev_s)
        if cap >= Q:
            minutes = j + 1
            break

    if minutes is not None:
        return ScheduleResult(minutes=minutes, days=None, flags=flags)

    flags.append("MULTI_DAY")
    denom = rho * adv20_shares if adv20_shares > 0 and rho > 0 else 0.0
    days = (Q / denom) if denom > 0 else None
    return ScheduleResult(minutes=None, days=days, flags=flags)
