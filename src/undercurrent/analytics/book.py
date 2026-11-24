"""FORMULAS §B1–B10 — book primitives, attribution, pull/sweep/thin on L1–L3."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from undercurrent.analytics.stats import empirical_pct
from undercurrent.market_rules import is_continuous_phase, tick_size, ticks_between

# Metric names — specs/005-book-integrity/contracts/metrics.md
B_SPREAD_TICKS = "B.spread_ticks"
B_DEPTH_BID_VND = "B.depth_bid_vnd"
B_DEPTH_ASK_VND = "B.depth_ask_vnd"
B_OBI = "B.obi"
B_WOBI = "B.wobi"
B_OFI = "B.ofi"
B_CR_BID = "B.cr_bid"
B_CR_ASK = "B.cr_ask"
B_ZCR_BID = "B.zcr_bid"
B_ZCR_ASK = "B.zcr_ask"
B_THIN_BOOK = "B.thin_book"
B_TAU_REC_BID = "B.tau_rec_bid"
B_TAU_REC_ASK = "B.tau_rec_ask"
B_PULL_COUNT_BID = "B.pull_count_bid"
B_PULL_COUNT_ASK = "B.pull_count_ask"

METRIC_NAMES: tuple[str, ...] = (
    B_SPREAD_TICKS,
    B_DEPTH_BID_VND,
    B_DEPTH_ASK_VND,
    B_OBI,
    B_WOBI,
    B_OFI,
    B_CR_BID,
    B_CR_ASK,
    B_ZCR_BID,
    B_ZCR_ASK,
    B_THIN_BOOK,
    B_TAU_REC_BID,
    B_TAU_REC_ASK,
    B_PULL_COUNT_BID,
    B_PULL_COUNT_ASK,
)

AMBIGUOUS_EXEC = "AMBIGUOUS_EXEC"
PRICE_LIMIT_LEVEL = "PRICE_LIMIT_LEVEL"
EMPTY_L1 = "EMPTY_L1"
CROSSED_OR_LOCKED_BOOK = "CROSSED_OR_LOCKED_BOOK"
NON_CONT_PHASE = "NON_CONT_PHASE"
NON_NUMERIC_L1 = "NON_NUMERIC_L1"
CENSORED_CAP = "CENSORED_CAP"
CENSORED_PHASE = "CENSORED_PHASE"


@dataclass(frozen=True, slots=True)
class BookLevel:
    price: float
    qty: int


@dataclass(frozen=True, slots=True)
class BookSnapshot:
    bid: list[BookLevel]  # best first; use at most 3
    ask: list[BookLevel]


class BookSide(StrEnum):
    BID = "BID"
    ASK = "ASK"


@dataclass(frozen=True, slots=True)
class BookParams:
    """Thresholds from configs/analytics.yaml `book` — never hardcode in logic."""

    wall_size_pct: float
    wall_min_snapshots: int
    wall_min_age_sec: float
    l1_min_age_sec: float
    echo_lookback_sec: float
    echo_exec_frac: float
    pull_removed_frac: float
    pull_max_seconds: float
    thin_book_depth_pct: float
    thin_book_spread_ticks: float
    resilience_recovery_frac: float
    resilience_censor_sec: float
    trap_window_min: float
    trap_min_pulls: int
    trap_cancel_z: float
    cooldown_min: float
    level_size_min_points: int = 300
    level_size_sample_cap: int = 2000
    stale_book_max_sec: float = 1.0
    reprice_moved_frac: float = 0.50
    reprice_look_max_sec: float = 1.0
    reprice_max_ticks: int = 3
    multi_pull_enabled: bool = False
    multi_pull_min_levels: int = 2
    multi_pull_max_sec: float = 1.0
    multi_pull_level_frac: float = 0.50
    multi_level_shift_frac: float = 0.10
    qty_max_lookback_frames: int = 32


def book_params_from_cfg(book: dict[str, Any]) -> BookParams:
    """Build BookParams from analytics.yaml `book` section."""
    return BookParams(
        wall_size_pct=float(book["wall_size_pct"]),
        wall_min_snapshots=int(book["wall_min_snapshots"]),
        wall_min_age_sec=float(book.get("wall_min_age_sec", 1.0)),
        l1_min_age_sec=float(book.get("l1_min_age_sec", 3.0)),
        echo_lookback_sec=float(book.get("echo_lookback_sec", 2.0)),
        echo_exec_frac=float(book.get("echo_exec_frac", 0.50)),
        pull_removed_frac=float(book["pull_removed_frac"]),
        pull_max_seconds=float(book["pull_max_seconds"]),
        thin_book_depth_pct=float(book["thin_book_depth_pct"]),
        thin_book_spread_ticks=float(book["thin_book_spread_ticks"]),
        resilience_recovery_frac=float(book["resilience_recovery_frac"]),
        resilience_censor_sec=float(book["resilience_censor_sec"]),
        trap_window_min=float(book["trap_window_min"]),
        trap_min_pulls=int(book["trap_min_pulls"]),
        trap_cancel_z=float(book["trap_cancel_z"]),
        cooldown_min=float(book["cooldown_min"]),
        level_size_min_points=int(book.get("level_size_min_points", 300)),
        level_size_sample_cap=int(book.get("level_size_sample_cap", 2000)),
        stale_book_max_sec=float(book.get("stale_book_max_sec", 1.0)),
        reprice_moved_frac=float(book.get("reprice_moved_frac", 0.50)),
        reprice_look_max_sec=float(book.get("reprice_look_max_sec", 1.0)),
        reprice_max_ticks=int(book.get("reprice_max_ticks", 3)),
        multi_pull_enabled=bool(book.get("multi_pull_enabled", False)),
        multi_pull_min_levels=int(book.get("multi_pull_min_levels", 2)),
        multi_pull_max_sec=float(book.get("multi_pull_max_sec", 1.0)),
        multi_pull_level_frac=float(book.get("multi_pull_level_frac", 0.50)),
        multi_level_shift_frac=float(book.get("multi_level_shift_frac", 0.10)),
        qty_max_lookback_frames=int(book.get("qty_max_lookback_frames", 32)),
    )


def confirm_window_sec(params: BookParams) -> float:
    """FORMULAS §B8 — confirm horizon after t1."""
    return max(float(params.stale_book_max_sec), 1.0)


def is_aggressor_echo(
    *,
    exec_at_level: int,
    wall_qty_t0: int,
    params: BookParams,
) -> bool:
    """FORMULAS §B8 — filled aggressor echoed as a brief wall (ECHO_SUPPRESSED)."""
    if wall_qty_t0 <= 0:
        return False
    return int(exec_at_level) >= params.echo_exec_frac * int(wall_qty_t0)


def snap_level_qtys(snap: BookSnapshot) -> list[float]:
    """L1–L3 qty both sides — level-size baseline observations."""
    out: list[float] = []
    for lv in snap.bid[:3]:
        out.append(float(lv.qty))
    for lv in snap.ask[:3]:
        out.append(float(lv.qty))
    return out


def reservoir_add(
    sample: list[float],
    values: Sequence[float],
    *,
    seen: int,
    max_n: int,
    rng_seed: int = 0,
) -> int:
    """Deterministic reservoir sample; returns updated ``seen`` count.

    When ``len(sample) < max_n``, append. Else Algorithm R with index
    ``(rng_seed * 1_000_003 + n_seen * 2654435761) % n_seen`` so replay is stable
    without mutable RNG state.
    """
    n_seen = seen
    for v in values:
        n_seen += 1
        if len(sample) < max_n:
            sample.append(float(v))
        else:
            j = (rng_seed * 1_000_003 + n_seen * 2654435761) % n_seen
            if j < max_n:
                sample[j] = float(v)
    return n_seen


WARMUP_SAME_SESSION = "WARMUP_SAME_SESSION"
STALE_BOOK = "STALE_BOOK"


def books_equal(a: BookSnapshot, b: BookSnapshot) -> bool:
    """Exact L1–L3 price/qty equality (both sides)."""
    return (
        [(lv.price, lv.qty) for lv in a.bid[:3]]
        == [(lv.price, lv.qty) for lv in b.bid[:3]]
        and [(lv.price, lv.qty) for lv in a.ask[:3]]
        == [(lv.price, lv.qty) for lv in b.ask[:3]]
    )


def is_stale_book_reversion(
    prev: BookSnapshot,
    mid: BookSnapshot,
    nxt: BookSnapshot,
    *,
    prev_ts: datetime,
    next_ts: datetime,
    max_sec: float = 1.0,
) -> bool:
    """FORMULAS §B8a — A→B→A within ``max_sec`` ⇒ middle B is STALE_BOOK."""
    dt = (next_ts - prev_ts).total_seconds()
    if dt < 0 or dt > max_sec:
        return False
    if not books_equal(prev, nxt):
        return False
    if books_equal(prev, mid):
        return False
    return True


def level_qty_in_window(
    snap: BookSnapshot, *, side: BookSide, price: float
) -> int | None:
    """Qty at ``price`` if inside visible window; 0 if absent-in-window; None if outside.

    FORMULAS §B6 window: ask ``p ≤ amax``; bid ``p ≥ bmin``.
    """
    levels = _levels(snap.ask if side is BookSide.ASK else snap.bid)
    if not levels:
        return None
    for lv in levels:
        if lv.price == price:
            return int(lv.qty)
    if side is BookSide.ASK:
        amax = max(lv.price for lv in levels)
        return 0 if price <= amax else None
    bmin = min(lv.price for lv in levels)
    return 0 if price >= bmin else None


def net_cancel(*, qty0: int, qty_t1: int, exec_sum: int) -> int:
    """FORMULAS §B8 — NetCancel(p) = q_t0 − q_t1 − Σ Exec over (t0, t1]."""
    return int(qty0) - int(qty_t1) - int(exec_sum)


def trap_fires(*, pull_count: int, z_cr: float | None, params: BookParams) -> bool:
    """FORMULAS §B11 — ≥ trap_min_pulls in window AND zCR ≥ trap_cancel_z."""
    if z_cr is None:
        return False
    return pull_count >= params.trap_min_pulls and z_cr >= params.trap_cancel_z


def cancel_ratio(*, cancel_sum: int, depth_prev_sum: int) -> float | None:
    """FORMULAS §B7 — CR = Σ Cancel / Σ D_{t−1}; None if denominator 0."""
    if depth_prev_sum <= 0:
        return None
    return float(cancel_sum) / float(depth_prev_sum)


@dataclass(frozen=True, slots=True)
class AttributionResult:
    """§B5 attribution for one accepted interval.

    ``exec_*`` = this interval's walk against the virtual book V.
    ``exec_*_since_observed`` = Σ allocations since the last distinct observed book
    (includes this interval); use for §B7 Cancel when the book changed.
    """

    exec_bid: dict[float, int]
    exec_ask: dict[float, int]
    side: BookSide | None
    ambiguous: bool
    flags: list[str]
    exec_bid_since_observed: dict[float, int] = field(default_factory=dict)
    exec_ask_since_observed: dict[float, int] = field(default_factory=dict)
    book_changed: bool = False


@dataclass(frozen=True, slots=True)
class WallState:
    side: BookSide
    price: float
    t0: datetime
    qty0: int
    dist_t0: int
    consecutive: int
    first_seen: datetime | None = None


@dataclass(frozen=True, slots=True)
class PullEvent:
    side: BookSide
    price: float
    t0: datetime
    t1: datetime
    qty: int
    qty_vnd: float
    dist_t0: int
    dist_t1: int
    dt_seconds: float
    cancel_sum: int
    at_touch: bool = False
    retreated_qty: int = 0


@dataclass(frozen=True, slots=True)
class RepriceEvent:
    """FORMULAS §B8.1 — aggressive same-side move of wall qty."""

    side: BookSide
    price: float
    new_price: float
    t0: datetime
    t1: datetime
    wall_qty_t0: int
    moved_qty: int
    cancelled_net: int
    gross_drop: int
    dist_t0: int
    dist_t1: int
    dt_seconds: float
    at_touch: bool = False


@dataclass(frozen=True, slots=True)
class MultiLevelPullEvent:
    """FORMULAS §B8.4 — multi-level cancel cluster on one side."""

    side: BookSide
    t1: datetime
    levels: tuple[tuple[float, int], ...]  # (price, gross_drop)
    total_qty: int
    total_vnd: float


def _levels(side: list[BookLevel]) -> list[BookLevel]:
    return side[:3]


def _finite(x: float) -> bool:
    return math.isfinite(x)


def book_interval_valid(snap: BookSnapshot, *, phase: str) -> tuple[bool, list[str]]:
    """FORMULAS §B5a — skip interval if empty/non-numeric L1, crossed/locked, or non-CONT."""
    flags: list[str] = []
    if not is_continuous_phase(phase):
        flags.append(NON_CONT_PHASE)
    bids, asks = _levels(snap.bid), _levels(snap.ask)
    if not bids or not asks:
        flags.append(EMPTY_L1)
        return False, flags
    b1, a1 = bids[0].price, asks[0].price
    if not _finite(b1) or not _finite(a1):
        flags.append(NON_NUMERIC_L1)
        return False, flags
    if b1 >= a1:
        flags.append(CROSSED_OR_LOCKED_BOOK)
    return (len(flags) == 0), flags


def price_limit_level(price: float, *, floor: float, ceiling: float) -> bool:
    """FORMULAS §B5a — True when level sits at session floor or ceiling."""
    return price == floor or price == ceiling


def spread_ticks(snap: BookSnapshot, *, tick_size: float) -> float | None:
    """FORMULAS §B1 — (ask1 − bid1) / tick_size."""
    bids, asks = _levels(snap.bid), _levels(snap.ask)
    if not bids or not asks or tick_size <= 0:
        return None
    return (asks[0].price - bids[0].price) / tick_size


def depth_shares(snap: BookSnapshot) -> tuple[int, int] | None:
    bids, asks = _levels(snap.bid), _levels(snap.ask)
    if not bids or not asks:
        return None
    return sum(b.qty for b in bids), sum(a.qty for a in asks)


def depth_vnd(snap: BookSnapshot) -> tuple[float, float] | None:
    """FORMULAS §B2 — Σ price·qty on each side (L1–L3)."""
    bids, asks = _levels(snap.bid), _levels(snap.ask)
    if not bids or not asks:
        return None
    db = sum(b.price * b.qty for b in bids)
    da = sum(a.price * a.qty for a in asks)
    return float(db), float(da)


def obi(snap: BookSnapshot, *, eps: float = 1e-12) -> float | None:
    """FORMULAS §B3 OBI ∈ [−1, 1]."""
    d = depth_shares(snap)
    if d is None:
        return None
    db, da = d
    return (db - da) / (db + da + eps)


def wobi(snap: BookSnapshot, *, eps: float = 1e-12) -> float | None:
    """FORMULAS §B3 WOBI with weights w_k = 1/k."""
    bids, asks = _levels(snap.bid), _levels(snap.ask)
    if not bids or not asks:
        return None
    wb = sum((1.0 / (i + 1)) * b.qty for i, b in enumerate(bids))
    wa = sum((1.0 / (i + 1)) * a.qty for i, a in enumerate(asks))
    return (wb - wa) / (wb + wa + eps)


def _cks_contrib(prev_px: float, prev_qty: int, cur_px: float, cur_qty: int, *, bid: bool) -> int:
    """Cont–Kukanov–Stoikov contribution for one level."""
    if bid:
        ge = 1 if cur_px >= prev_px else 0
        le = 1 if cur_px <= prev_px else 0
        return ge * cur_qty - le * prev_qty
    le = 1 if cur_px <= prev_px else 0
    ge = 1 if cur_px >= prev_px else 0
    return le * cur_qty - ge * prev_qty


def ofi_l1_l3(prev: BookSnapshot, cur: BookSnapshot) -> int:
    """FORMULAS §B4 — OFI = Σ_{k=1..3} (e_b,k − e_a,k)."""
    total = 0
    for k in range(3):
        if k < len(prev.bid) and k < len(cur.bid):
            pb, cb = prev.bid[k], cur.bid[k]
            eb = _cks_contrib(pb.price, pb.qty, cb.price, cb.qty, bid=True)
        else:
            eb = 0
        if k < len(prev.ask) and k < len(cur.ask):
            pa, ca = prev.ask[k], cur.ask[k]
            ea = _cks_contrib(pa.price, pa.qty, ca.price, ca.qty, bid=False)
        else:
            ea = 0
        total += eb - ea
    return total


def _side_from_quote(
    *,
    prev: BookSnapshot,
    last_px: float,
    prev_last: float,
    vwap: float | None,
) -> BookSide | None:
    """FORMULAS §B5 side: VWAP/last vs L1, else Lee–Ready tick rule."""
    if not prev.ask or not prev.bid:
        return None
    a1 = prev.ask[0].price
    b1 = prev.bid[0].price
    if vwap is not None:
        if vwap >= a1:
            return BookSide.ASK
        if vwap <= b1:
            return BookSide.BID
    if last_px >= a1:
        return BookSide.ASK
    if last_px <= b1:
        return BookSide.BID
    if last_px > prev_last:
        return BookSide.ASK
    if last_px < prev_last:
        return BookSide.BID
    return None


def _walk_levels(
    levels: list[BookLevel],
    *,
    delta_vol: int,
    last_px: float,
    ask_side: bool,
) -> dict[float, int]:
    """Allocate ΔV best→outward while price does not exceed last_t (ask) / fall below (bid)."""
    rem = delta_vol
    out: dict[float, int] = {}
    for lv in _levels(levels):
        if rem <= 0:
            break
        if ask_side:
            if lv.price > last_px:
                break
        elif lv.price < last_px:
            break
        take = min(rem, lv.qty)
        if take > 0:
            out[lv.price] = out.get(lv.price, 0) + take
            rem -= take
    return out


def _walk_and_deplete(
    v_side: dict[float, int],
    order: Sequence[float],
    *,
    delta_vol: int,
    last_px: float,
    ask_side: bool,
) -> dict[float, int]:
    """FORMULAS §B5 — walk virtual book V, depleting remaining qty at each price."""
    rem = delta_vol
    out: dict[float, int] = {}
    for price in order:
        if rem <= 0:
            break
        qty = int(v_side.get(price, 0))
        if qty <= 0:
            continue
        if ask_side:
            if price > last_px:
                break
        elif price < last_px:
            break
        take = min(rem, qty)
        if take > 0:
            out[price] = out.get(price, 0) + take
            v_side[price] = qty - take
            rem -= take
    return out


def _merge_exec(a: dict[float, int], b: dict[float, int]) -> dict[float, int]:
    out = dict(a)
    for p, q in b.items():
        out[p] = out.get(p, 0) + int(q)
    return out


def _book_price_bounds(prev: BookSnapshot) -> tuple[float, float] | None:
    bids, asks = _levels(prev.bid), _levels(prev.ask)
    if not bids or not asks:
        return None
    prices = [lv.price for lv in bids] + [lv.price for lv in asks]
    return min(prices), max(prices)


def _implied_vwap(exec_map: dict[float, int]) -> float | None:
    total_q = sum(exec_map.values())
    if total_q <= 0:
        return None
    return sum(p * q for p, q in exec_map.items()) / total_q


@dataclass
class VirtualBookState:
    """FORMULAS §B5 — virtual book V = last observed book − allocations since then."""

    observed: BookSnapshot | None = None
    v_bid: dict[float, int] = field(default_factory=dict)
    v_ask: dict[float, int] = field(default_factory=dict)
    bid_order: list[float] = field(default_factory=list)
    ask_order: list[float] = field(default_factory=list)
    pending_exec_bid: dict[float, int] = field(default_factory=dict)
    pending_exec_ask: dict[float, int] = field(default_factory=dict)

    def reset(self, snap: BookSnapshot) -> None:
        """Set observed book and refill V (clears pending executions)."""
        self.observed = snap
        self.bid_order = [lv.price for lv in _levels(snap.bid)]
        self.ask_order = [lv.price for lv in _levels(snap.ask)]
        self.v_bid = {lv.price: int(lv.qty) for lv in _levels(snap.bid)}
        self.v_ask = {lv.price: int(lv.qty) for lv in _levels(snap.ask)}
        self.pending_exec_bid = {}
        self.pending_exec_ask = {}

    def on_interval(
        self,
        *,
        cur: BookSnapshot,
        delta_vol: int,
        last_px: float,
        prev_last: float,
        delta_val: float | None = None,
        exchange: str = "HOSE",
        config: dict[str, Any] | None = None,
    ) -> AttributionResult:
        """Allocate ΔV against V; on a new observed book, credit Σ Exec since prior book."""
        empty = AttributionResult(
            exec_bid={}, exec_ask={}, side=None, ambiguous=False, flags=[]
        )
        if self.observed is None:
            self.reset(cur)
            return empty

        observed = self.observed
        book_changed = not books_equal(observed, cur)

        vwap: float | None = None
        if delta_val is not None and delta_vol > 0:
            vwap = delta_val / delta_vol

        side = _side_from_quote(
            prev=observed, last_px=last_px, prev_last=prev_last, vwap=vwap
        )
        flags: list[str] = []
        ambiguous = False

        bounds = _book_price_bounds(observed)
        if vwap is not None and bounds is not None:
            lo, hi = bounds
            if vwap < lo or vwap > hi:
                ambiguous = True
                flags.append(AMBIGUOUS_EXEC)

        exec_bid: dict[float, int] = {}
        exec_ask: dict[float, int] = {}
        if delta_vol > 0 and observed.bid and observed.ask:
            if side is BookSide.ASK:
                exec_ask = _walk_and_deplete(
                    self.v_ask,
                    self.ask_order,
                    delta_vol=delta_vol,
                    last_px=last_px,
                    ask_side=True,
                )
            elif side is BookSide.BID:
                exec_bid = _walk_and_deplete(
                    self.v_bid,
                    self.bid_order,
                    delta_vol=delta_vol,
                    last_px=last_px,
                    ask_side=False,
                )
            else:
                half = delta_vol // 2
                if self.bid_order:
                    p0 = self.bid_order[0]
                    take_b = min(half, int(self.v_bid.get(p0, 0)))
                    if take_b:
                        exec_bid = {p0: take_b}
                        self.v_bid[p0] = int(self.v_bid.get(p0, 0)) - take_b
                if self.ask_order:
                    p0 = self.ask_order[0]
                    take_a = min(delta_vol - half, int(self.v_ask.get(p0, 0)))
                    if take_a:
                        exec_ask = {p0: take_a}
                        self.v_ask[p0] = int(self.v_ask.get(p0, 0)) - take_a

        if not ambiguous and vwap is not None:
            implied = _implied_vwap({**exec_bid, **exec_ask})
            if implied is not None and observed.bid and observed.ask:
                mid_ref = (observed.bid[0].price + observed.ask[0].price) / 2.0
                tick = float(tick_size(exchange, mid_ref, config=config))
                if tick > 0 and abs(implied - vwap) > tick:
                    ambiguous = True
                    flags.append(AMBIGUOUS_EXEC)

        self.pending_exec_bid = _merge_exec(self.pending_exec_bid, exec_bid)
        self.pending_exec_ask = _merge_exec(self.pending_exec_ask, exec_ask)
        since_bid = dict(self.pending_exec_bid)
        since_ask = dict(self.pending_exec_ask)

        if book_changed:
            self.reset(cur)

        return AttributionResult(
            exec_bid=exec_bid,
            exec_ask=exec_ask,
            side=side,
            ambiguous=ambiguous,
            flags=flags,
            exec_bid_since_observed=since_bid,
            exec_ask_since_observed=since_ask,
            book_changed=book_changed,
        )


def attribute_exec(
    *,
    prev: BookSnapshot,
    delta_vol: int,
    last_px: float,
    prev_last: float,
    delta_val: float | None = None,
    exchange: str = "HOSE",
    config: dict[str, Any] | None = None,
) -> AttributionResult:
    """FORMULAS §B5 — one-shot attribution against ``prev`` as the observed book.

    Stateful multi-interval allocation uses :class:`VirtualBookState`.
    """
    vb = VirtualBookState()
    vb.reset(prev)
    # Allocate against V=prev without treating cur as a book change: pass prev as cur
    return vb.on_interval(
        cur=prev,
        delta_vol=delta_vol,
        last_px=last_px,
        prev_last=prev_last,
        delta_val=delta_val,
        exchange=exchange,
        config=config,
    )


def trade_side_exec(
    *,
    prev: BookSnapshot,
    last_px: float,
    prev_last: float,
    delta_vol: int,
    delta_val: float | None = None,
    exchange: str = "HOSE",
    config: dict[str, Any] | None = None,
) -> tuple[int, int]:
    """FORMULAS §B5 — thin wrapper: (Σ exec_bid, Σ exec_ask) for F003 call sites."""
    r = attribute_exec(
        prev=prev,
        delta_vol=delta_vol,
        delta_val=delta_val,
        last_px=last_px,
        prev_last=prev_last,
        exchange=exchange,
        config=config,
    )
    return sum(r.exec_bid.values()), sum(r.exec_ask.values())


def removed_depth_per_level(
    prev: BookSnapshot, cur: BookSnapshot, *, side: BookSide
) -> dict[float, int]:
    """FORMULAS §B6 — Rem_p for levels still inside the visible window.

    Ask: p ≤ amax_t (far-end scroll-out p > amax_t is not removal).
    Bid: p ≥ bmin_t (far-end scroll-out p < bmin_t is not removal).
    """
    if side is BookSide.ASK:
        prev_lv = _levels(prev.ask)
        cur_lv = _levels(cur.ask)
        if not cur_lv:
            return {}
        amax = cur_lv[-1].price
        cur_map = {lv.price: lv.qty for lv in cur_lv}
        out: dict[float, int] = {}
        for lv in prev_lv:
            if lv.price <= amax:
                rem = max(0, lv.qty - cur_map.get(lv.price, 0))
                if rem > 0:
                    out[lv.price] = rem
        return out
    prev_lv = _levels(prev.bid)
    cur_lv = _levels(cur.bid)
    if not cur_lv:
        return {}
    bmin = cur_lv[-1].price
    cur_map = {lv.price: lv.qty for lv in cur_lv}
    out = {}
    for lv in prev_lv:
        if lv.price >= bmin:
            rem = max(0, lv.qty - cur_map.get(lv.price, 0))
            if rem > 0:
                out[lv.price] = rem
    return out


def removed_depth(prev: BookSnapshot, cur: BookSnapshot, *, side: BookSide) -> int:
    """FORMULAS §B6 — depth removed at prices still inside the visible window."""
    return sum(removed_depth_per_level(prev, cur, side=side).values())


def cancellations_per_level(
    removed: dict[float, int],
    exec_map: dict[float, int],
    *,
    ambiguous: bool = False,
) -> dict[float, int]:
    """FORMULAS §B7 — Cancel_t(p) = max(0, Rem_p − Exec_t(p)); 0 if AMBIGUOUS_EXEC."""
    keys = set(removed) | set(exec_map)
    if ambiguous:
        return {p: 0 for p in keys}
    return {p: max(0, removed.get(p, 0) - exec_map.get(p, 0)) for p in keys}


def cancellations(
    *,
    removed_bid: int,
    removed_ask: int,
    exec_bid: int,
    exec_ask: int,
    ambiguous: bool = False,
) -> tuple[int, int]:
    """FORMULAS §B7 — Cancel = max(0, Removed − Exec); zeros when AMBIGUOUS_EXEC."""
    if ambiguous:
        return 0, 0
    return max(0, removed_bid - exec_bid), max(0, removed_ask - exec_ask)


def _percentile_threshold(sample: Sequence[float], pct: float) -> float | None:
    """Value at empirical percentile ``pct`` (e.g. 0.90) of ``sample``."""
    if not sample:
        return None
    s = sorted(float(x) for x in sample)
    if pct <= 0:
        return s[0]
    if pct >= 1:
        return s[-1]
    idx = pct * (len(s) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    frac = idx - lo
    return s[lo] * (1.0 - frac) + s[hi] * frac


@dataclass(frozen=True, slots=True)
class WallUpdate:
    """Result of ``WallRegistry.on_snapshot`` — newly armed / dropped keys."""

    newly_armed: tuple[tuple[BookSide, float], ...] = ()
    dropped: tuple[tuple[BookSide, float], ...] = ()


@dataclass
class WallRegistry:
    """FORMULAS §B8 — track large levels across distinct accepted book states."""

    level_size_baseline: list[float]
    params: BookParams
    level_size_warmup: bool = False
    level_size_seen: int = 0
    # Distinct-state count at (side, price) while continuous & ≥ wall size
    _streak: dict[tuple[BookSide, float], int] = field(default_factory=dict)
    _last_qty: dict[tuple[BookSide, float], int] = field(default_factory=dict)
    _first_seen: dict[tuple[BookSide, float], datetime] = field(default_factory=dict)
    # One persistence pulse when age first crosses the threshold (flat walls).
    _age_pulsed: dict[tuple[BookSide, float], bool] = field(default_factory=dict)
    _armed: dict[tuple[BookSide, float], WallState] = field(default_factory=dict)
    # Session diagnostics for 0-pull report
    armed_ever_bid: int = 0
    armed_ever_ask: int = 0
    cancel_touch_bid: int = 0
    cancel_touch_ask: int = 0
    echo_suppressed_n: int = 0
    _armed_logged: set[tuple[BookSide, float]] = field(default_factory=set)
    _cancel_logged: set[tuple[BookSide, float]] = field(default_factory=set)
    # Cached pctile of baseline (sorting 2k floats every snapshot dominated the hot path).
    # Refresh every N reservoir updates; lag ≪ sample for pct90 stability.
    _wall_qty_min_cache: float | None = None
    _wall_qty_updates: int = 0

    def _wall_qty_min(self) -> float | None:
        n = len(self.level_size_baseline)
        if n < self.params.level_size_min_points:
            return None
        if self._wall_qty_min_cache is not None:
            return self._wall_qty_min_cache
        val = _percentile_threshold(self.level_size_baseline, self.params.wall_size_pct)
        self._wall_qty_min_cache = val
        return val

    def wall_qty_threshold(self) -> float | None:
        """Public pct90 wall size threshold (FORMULAS §B8 / §B8.4)."""
        return self._wall_qty_min()

    def ingest_level_sizes(self, values: Sequence[float], *, rng_seed: int = 0) -> None:
        """Append / reservoir-sample level qtys (same-session cold-start)."""
        self.level_size_seen = reservoir_add(
            self.level_size_baseline,
            values,
            seen=self.level_size_seen,
            max_n=self.params.level_size_sample_cap,
            rng_seed=rng_seed,
        )
        self._wall_qty_updates += 1
        n = len(self.level_size_baseline)
        # Refresh while warming under min_points; then every 32 reservoir updates.
        if n < self.params.level_size_min_points or self._wall_qty_updates % 32 == 0:
            self._wall_qty_min_cache = None

    def note_cancel_touch(self, side: BookSide, price: float) -> None:
        key = (side, price)
        if key in self._cancel_logged:
            return
        self._cancel_logged.add(key)
        if side is BookSide.BID:
            self.cancel_touch_bid += 1
        else:
            self.cancel_touch_ask += 1

    def pull_absence_reason(self, *, side: BookSide, pull_count: int) -> str:
        """Human-readable why a side has zero pulls (report)."""
        if pull_count > 0:
            return "ok"
        if len(self.level_size_baseline) < self.params.level_size_min_points:
            if self.level_size_warmup:
                return WARMUP_SAME_SESSION
            return "no baseline yet"
        armed = self.armed_ever_bid if side is BookSide.BID else self.armed_ever_ask
        touched = self.cancel_touch_bid if side is BookSide.BID else self.cancel_touch_ask
        if armed == 0:
            return "no wall ≥ pct90 observed"
        if touched == 0:
            return "walls seen but none cancelled"
        return "walls seen but none cancelled"

    def _drop_key(
        self,
        key: tuple[BookSide, float],
        *,
        dropped: list[tuple[BookSide, float]],
    ) -> None:
        self._streak.pop(key, None)
        self._last_qty.pop(key, None)
        self._first_seen.pop(key, None)
        self._age_pulsed.pop(key, None)
        if key in self._armed:
            self._armed.pop(key, None)
            dropped.append(key)

    def on_snapshot(
        self,
        snap: BookSnapshot,
        *,
        ts: datetime,
        exchange: str,
        floor: float,
        ceiling: float,
        config: dict[str, Any] | None = None,
        exec_since_first: dict[tuple[BookSide, float], int] | None = None,
    ) -> WallUpdate:
        """Update distinct-state presence; arm after N distinct + age (FORMULAS §B8)."""
        qty_min = self._wall_qty_min()
        newly: list[tuple[BookSide, float]] = []
        dropped: list[tuple[BookSide, float]] = []
        if qty_min is None:
            # Baseline still warming — do not arm or accumulate streaks yet
            return WallUpdate()
        seen: set[tuple[BookSide, float]] = set()
        exec_map = exec_since_first or {}
        for side, levels, best in (
            (BookSide.ASK, _levels(snap.ask), snap.ask[0].price if snap.ask else None),
            (BookSide.BID, _levels(snap.bid), snap.bid[0].price if snap.bid else None),
        ):
            if best is None:
                continue
            for lv in levels:
                key = (side, lv.price)
                seen.add(key)
                if price_limit_level(lv.price, floor=floor, ceiling=ceiling):
                    self._drop_key(key, dropped=dropped)
                    continue
                if lv.qty < qty_min:
                    self._drop_key(key, dropped=dropped)
                    continue
                prev_qty = self._last_qty.get(key)
                if key not in self._first_seen:
                    self._first_seen[key] = ts
                    self._streak[key] = 1
                    self._last_qty[key] = int(lv.qty)
                elif prev_qty is None or int(lv.qty) != int(prev_qty):
                    # Distinct book state at this level
                    self._streak[key] = self._streak.get(key, 0) + 1
                    self._last_qty[key] = int(lv.qty)
                first = self._first_seen[key]
                dist = ticks_between(exchange, lv.price, best, config=config)
                age_need = (
                    self.params.l1_min_age_sec
                    if dist == 0
                    else self.params.wall_min_age_sec
                )
                age_ok = (ts - first).total_seconds() >= age_need
                # Flat wall: identical frames do not increment, but crossing the
                # age threshold counts as one persistence "state" so a stable
                # level can still reach wall_min_snapshots (Bug 1 anti-flicker
                # still blocks sub-second echoes via age_ok).
                if (
                    age_ok
                    and ts > first  # need a later observation, not the first frame
                    and not self._age_pulsed.get(key, False)
                    and self._streak.get(key, 0) < self.params.wall_min_snapshots
                ):
                    self._streak[key] = self._streak.get(key, 0) + 1
                    self._age_pulsed[key] = True
                streak = self._streak.get(key, 0)
                echo_qty = int(exec_map.get(key, 0))
                if key not in self._armed:
                    if streak >= self.params.wall_min_snapshots and age_ok:
                        if is_aggressor_echo(
                            exec_at_level=echo_qty,
                            wall_qty_t0=int(lv.qty),
                            params=self.params,
                        ):
                            self.echo_suppressed_n += 1
                            continue
                        self._armed[key] = WallState(
                            side=side,
                            price=lv.price,
                            t0=ts,
                            qty0=lv.qty,
                            dist_t0=dist,
                            consecutive=streak,
                            first_seen=first,
                        )
                        newly.append(key)
                        if key not in self._armed_logged:
                            self._armed_logged.add(key)
                            if side is BookSide.BID:
                                self.armed_ever_bid += 1
                            else:
                                self.armed_ever_ask += 1
                else:
                    prev = self._armed[key]
                    # Peak wall size during the arm episode (FORMULAS §B8 wall_qty_t0)
                    self._armed[key] = WallState(
                        side=prev.side,
                        price=prev.price,
                        t0=prev.t0,
                        qty0=max(prev.qty0, int(lv.qty)),
                        dist_t0=prev.dist_t0,
                        consecutive=streak,
                        first_seen=prev.first_seen or first,
                    )
        for key in list(self._streak):
            if key not in seen:
                self._drop_key(key, dropped=dropped)
        return WallUpdate(newly_armed=tuple(newly), dropped=tuple(dropped))

    def armed_wall(self, side: BookSide, price: float) -> WallState | None:
        return self._armed.get((side, price))

    def armed_walls(self) -> list[WallState]:
        return list(self._armed.values())

    def first_seen_at(self, side: BookSide, price: float) -> datetime | None:
        return self._first_seen.get((side, price))

    def tracked_levels(self) -> list[tuple[BookSide, float, datetime]]:
        """(side, price, first_seen) for levels currently accumulating presence."""
        return [(s, p, t) for (s, p), t in self._first_seen.items()]


def detect_pull(
    *,
    wall: WallState,
    t1: datetime,
    net_cancel_qty: int,
    dist_t1: int,
    params: BookParams,
    at_touch: bool = False,
    retreated_qty: int = 0,
) -> PullEvent | None:
    """FORMULAS §B8.2 — GrossDrop ≥ frac·q0; dist decreased or L1 at_touch.

    Caller must confirm with the next accepted snapshot (level not restored).
    Mutually exclusive with REPRICE under default fracs (§B8.2).
    """
    dt = (t1 - wall.t0).total_seconds()
    if dt < 0 or dt > params.pull_max_seconds:
        return None
    if net_cancel_qty < params.pull_removed_frac * wall.qty0:
        return None
    if not at_touch and dist_t1 >= wall.dist_t0:
        return None
    return PullEvent(
        side=wall.side,
        price=wall.price,
        t0=wall.t0,
        t1=t1,
        qty=wall.qty0,
        qty_vnd=wall.price * wall.qty0,
        dist_t0=wall.dist_t0,
        dist_t1=dist_t1,
        dt_seconds=dt,
        cancel_sum=net_cancel_qty,
        at_touch=at_touch,
        retreated_qty=max(0, int(retreated_qty)),
    )


def pull_confirmed(*, q_t1: int, q_next: int) -> bool:
    """FORMULAS §B8 — a later accepted state does not restore the level above q_t1."""
    return int(q_next) <= int(q_t1)


def level_restored(*, q_t1: int, q_now: int) -> bool:
    """FORMULAS §B8 — qty above q_t1 ⇒ A→B→A flicker; suppress emit."""
    return int(q_now) > int(q_t1)


def _qty_at(snap: BookSnapshot, *, side: BookSide, price: float) -> int:
    q = level_qty_in_window(snap, side=side, price=price)
    return int(q or 0)


def aggressive_gain_at(
    *,
    side: BookSide,
    p: float,
    p_star: float,
    snap_t0: BookSnapshot,
    snap_t1: BookSnapshot,
    exec_at_p_star: int = 0,
) -> int:
    """Qty newly present at p* after removing exec attribution (FORMULAS §B8.1).

    If p* only had a nascent size at t0 (< 25% of t1), treat Moved as the t1 size
    (same-frame appearance; FPT 44,200 grew 2,400→104,900 one snap later).
    """
    if side is BookSide.BID:
        if p_star <= p:
            return 0
    elif p_star >= p:
        return 0
    q0 = _qty_at(snap_t0, side=side, price=p_star)
    q1 = _qty_at(snap_t1, side=side, price=p_star)
    ex = max(0, int(exec_at_p_star))
    if q1 <= 0:
        return 0
    if q0 < 0.25 * q1:
        return max(0, q1 - ex)
    return max(0, q1 - q0 - ex)


def classify_reprice(
    *,
    wall: WallState,
    t1: datetime,
    gross_drop: int,
    snap_t0: BookSnapshot,
    snap_t1: BookSnapshot,
    opposite_touch: float | None,
    params: BookParams,
    exchange: str,
    config: dict[str, Any] | None,
    exec_map_t1: dict[float, int] | None = None,
    at_touch: bool = False,
) -> RepriceEvent | None:
    """FORMULAS §B8.1 — pick best aggressive p*; moved_qty = min(Moved, GrossDrop).

    Destination next-snap confirm is the caller's responsibility.
    """
    if gross_drop <= 0:
        return None
    # Substantial drop vs wall size — avoid latching on tiny flicker GrossDrop
    if gross_drop < params.reprice_moved_frac * wall.qty0:
        return None
    dt = (t1 - wall.t0).total_seconds()
    if dt < 0 or dt > params.pull_max_seconds:
        return None
    levels = _levels(snap_t1.ask if wall.side is BookSide.ASK else snap_t1.bid)
    best: tuple[float, int] | None = None
    exec_map = exec_map_t1 or {}
    for lv in levels:
        p_star = float(lv.price)
        # within reprice_max_ticks of p
        try:
            n_ticks = ticks_between(exchange, wall.price, p_star, config=config)
        except (TypeError, ValueError):
            continue
        if n_ticks > params.reprice_max_ticks:
            continue
        # must not cross opposite touch
        if opposite_touch is not None:
            if wall.side is BookSide.BID and p_star >= opposite_touch:
                continue
            if wall.side is BookSide.ASK and p_star <= opposite_touch:
                continue
        moved = aggressive_gain_at(
            side=wall.side,
            p=wall.price,
            p_star=p_star,
            snap_t0=snap_t0,
            snap_t1=snap_t1,
            exec_at_p_star=int(exec_map.get(p_star, 0)),
        )
        if moved <= 0:
            continue
        if best is None or moved > best[1] or (moved == best[1] and p_star < best[0]):
            best = (p_star, moved)
    if best is None:
        return None
    p_star, moved_raw = best
    moved_qty = min(int(moved_raw), int(gross_drop))
    if moved_qty < params.reprice_moved_frac * gross_drop:
        return None
    cancelled_net = max(0, int(gross_drop) - moved_qty)
    if wall.side is BookSide.BID and snap_t1.bid:
        best_px = snap_t1.bid[0].price
    elif wall.side is BookSide.ASK and snap_t1.ask:
        best_px = snap_t1.ask[0].price
    else:
        best_px = wall.price
    try:
        dist1 = ticks_between(exchange, wall.price, best_px, config=config)
    except (TypeError, ValueError):
        dist1 = wall.dist_t0
    return RepriceEvent(
        side=wall.side,
        price=wall.price,
        new_price=p_star,
        t0=wall.t0,
        t1=t1,
        wall_qty_t0=wall.qty0,
        moved_qty=moved_qty,
        cancelled_net=cancelled_net,
        gross_drop=int(gross_drop),
        dist_t0=wall.dist_t0,
        dist_t1=dist1,
        dt_seconds=dt,
        at_touch=at_touch,
    )


def reprice_dest_confirmed(*, qty_dest_next: int, moved_qty: int) -> bool:
    """FORMULAS §B8.1 — qty at p* after t1′ ≥ 0.8 · moved_qty."""
    return int(qty_dest_next) >= int(0.8 * moved_qty)


def retreated_qty_at(
    *,
    side: BookSide,
    p: float,
    snap_t0: BookSnapshot,
    snap_t1: BookSnapshot,
) -> int:
    """Informational: qty gain at a less-aggressive price (deeper than p)."""
    levels = _levels(snap_t1.ask if side is BookSide.ASK else snap_t1.bid)
    total = 0
    for lv in levels:
        p2 = float(lv.price)
        if side is BookSide.BID:
            if p2 >= p:
                continue
        elif p2 <= p:
            continue
        q0 = _qty_at(snap_t0, side=side, price=p2)
        q1 = _qty_at(snap_t1, side=side, price=p2)
        total += max(0, q1 - q0)
    return total


def is_level_shift_suppressed(
    *,
    qty_t0_sum: int,
    qty_t1_sum: int,
    params: BookParams,
) -> bool:
    """FORMULAS §B8.4 — Σ qty across counted levels nearly unchanged (LEVEL_SHIFT)."""
    if qty_t0_sum <= 0:
        return False
    frac = float(params.multi_level_shift_frac)
    return abs(int(qty_t1_sum) - int(qty_t0_sum)) / float(qty_t0_sum) < frac


def detect_multi_level_pull(
    *,
    side: BookSide,
    t1: datetime,
    level_drops: Sequence[tuple[float, int, int, bool, bool]],
    # (price, q_t0, gross_drop, is_armed_wall, age_ok)
    wall_qty_threshold: float,
    params: BookParams,
    qty_t1_by_price: dict[float, int] | None = None,
    qty_cluster_t0_by_price: dict[float, int] | None = None,
) -> MultiLevelPullEvent | None | str:
    """FORMULAS §B8.4 — ≥N aged top-3 levels; Σ ≥ wall pct90; not a level-shift.

    Returns ``\"LEVEL_SHIFT_SUPPRESSED\"`` when the adjacent-level qty sum is
    nearly unchanged (diagnostic); ``None`` when gates fail; else the event.

    ``qty_cluster_t0_by_price`` is Σ-anchor at the start of the multi window
    (preferred for LEVEL_SHIFT); falls back to per-drop ``q0`` when omitted.
    """
    qualifying: list[tuple[float, int, int]] = []  # price, gd, q0
    for price, q0, gd, _armed, age_ok in level_drops:
        if q0 <= 0 or gd < params.multi_pull_level_frac * q0:
            continue
        if not age_ok:
            continue  # every counted level must satisfy age
        qualifying.append((float(price), int(gd), int(q0)))
    if len(qualifying) < params.multi_pull_min_levels:
        return None
    total = sum(gd for _, gd, _ in qualifying)
    if total < wall_qty_threshold:
        return None
    q_t1_map = qty_t1_by_price or {}
    q_t0_map = qty_cluster_t0_by_price or {}
    if q_t0_map:
        sum_t0 = sum(int(q_t0_map.get(px, q0)) for px, _, q0 in qualifying)
    else:
        sum_t0 = sum(q0 for _, _, q0 in qualifying)
    sum_t1 = sum(int(q_t1_map.get(px, 0)) for px, _, _ in qualifying)
    if is_level_shift_suppressed(qty_t0_sum=sum_t0, qty_t1_sum=sum_t1, params=params):
        return "LEVEL_SHIFT_SUPPRESSED"
    levels = [(px, gd) for px, gd, _ in qualifying]
    levels.sort(key=lambda x: x[0])
    total_vnd = sum(px * gd for px, gd in levels)
    return MultiLevelPullEvent(
        side=side,
        t1=t1,
        levels=tuple(levels),
        total_qty=total,
        total_vnd=float(total_vnd),
    )


def is_l1_fully_executed(
    prev: BookSnapshot,
    *,
    exec_map: dict[float, int],
    side: BookSide,
) -> bool:
    """True when §B5 allocation consumed the whole t−1 L1 qty on ``side``."""
    levels = _levels(prev.ask if side is BookSide.ASK else prev.bid)
    if not levels:
        return False
    l1 = levels[0]
    return exec_map.get(l1.price, 0) >= l1.qty and l1.qty > 0


def is_sweep(
    prev: BookSnapshot,
    cur: BookSnapshot,
    *,
    exec_map: dict[float, int],
    side: BookSide,
    ambiguous: bool,
) -> bool:
    """FORMULAS §B9 — full L1 exec AND best price moved; never if AMBIGUOUS_EXEC.

    Ask: ``a1_t > a1_{t−1}``. Bid: ``b1_t < b1_{t−1}``.
    """
    if ambiguous:
        return False
    if not is_l1_fully_executed(prev, exec_map=exec_map, side=side):
        return False
    if side is BookSide.ASK:
        if not prev.ask or not cur.ask:
            return False
        return cur.ask[0].price > prev.ask[0].price
    if not prev.bid or not cur.bid:
        return False
    return cur.bid[0].price < prev.bid[0].price


def sweep_pre_ref(
    prev: BookSnapshot,
    *,
    side: BookSide,
    tick_size: float,
) -> tuple[float, int, float] | None:
    """Pre-sweep ``(s_pre, Q_pre, l1_price)`` from t−1 snapshot. FORMULAS §B9."""
    levels = _levels(prev.ask if side is BookSide.ASK else prev.bid)
    if not levels:
        return None
    st = spread_ticks(prev, tick_size=tick_size)
    if st is None:
        return None
    return float(st), int(levels[0].qty), float(levels[0].price)


def sweep_recovered(
    snap: BookSnapshot,
    *,
    side: BookSide,
    s_pre: float,
    q_pre: int,
    tick_size: float,
    params: BookParams,
) -> bool:
    """FORMULAS §B9 — spread ≤ s_pre AND best-quote qty ≥ frac·Q_pre."""
    st = spread_ticks(snap, tick_size=tick_size)
    if st is None:
        return False
    if st > s_pre:
        return False
    levels = _levels(snap.ask if side is BookSide.ASK else snap.bid)
    if not levels:
        return False
    return levels[0].qty >= params.resilience_recovery_frac * q_pre


# Back-compat alias used by older call sites / tests before §B9 rewrite
def is_l1_sweep(
    prev: BookSnapshot,
    *,
    exec_map: dict[float, int],
    side: BookSide,
) -> bool:
    """Deprecated: L1 fully executed only — prefer :func:`is_sweep`."""
    return is_l1_fully_executed(prev, exec_map=exec_map, side=side)


def tau_lb(
    *,
    recovered: bool,
    tau_rec: float | None,
    elapsed_sec: float,
    censor: str | None,
    params: BookParams,
) -> float:
    """FORMULAS §B9 — lower-bound resilience time (seconds), always ≤ censor cap."""
    cap = float(params.resilience_censor_sec)
    if recovered and tau_rec is not None:
        return min(float(tau_rec), cap)
    if censor == CENSORED_CAP:
        return cap
    # Still recovering or CENSORED_PHASE: elapsed, but never above the 120 s cap
    return min(float(elapsed_sec), cap)


def thin_book(
    *,
    depth_vnd_total: float,
    depth_baseline: Sequence[float],
    spread_ticks: float,
    params: BookParams,
) -> bool:
    """FORMULAS §B10 — THIN_BOOK when depth pct ≤ threshold and spread_ticks ≥ min."""
    if not depth_baseline:
        return False
    pct = empirical_pct(depth_vnd_total, list(depth_baseline))
    return pct <= params.thin_book_depth_pct and spread_ticks >= params.thin_book_spread_ticks


def tau_pct90(samples: Sequence[float], *, pct: float = 0.90) -> float | None:
    """Empirical percentile of τ_lb samples for §B11 HIGH leg."""
    return _percentile_threshold(samples, pct)
