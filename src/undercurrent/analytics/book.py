"""FORMULAS §B1–B7 — book primitives on visible levels 1–3 only."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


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


def _levels(side: list[BookLevel]) -> list[BookLevel]:
    return side[:3]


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
    # ask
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


def trade_side_exec(
    *,
    prev: BookSnapshot,
    last_px: float,
    prev_last: float,
    delta_vol: int,
) -> tuple[int, int]:
    """FORMULAS §B5 — (exec_bid, exec_ask) shares attributed this interval."""
    if delta_vol <= 0 or not prev.ask or not prev.bid:
        return 0, 0
    a1 = prev.ask[0].price
    b1 = prev.bid[0].price
    if last_px >= a1:
        return 0, delta_vol
    if last_px <= b1:
        return delta_vol, 0
    # Lee–Ready tick rule vs previous last
    if last_px > prev_last:
        return 0, delta_vol
    if last_px < prev_last:
        return delta_vol, 0
    # unchanged last: split half (integer floor/ceil)
    half = delta_vol // 2
    return half, delta_vol - half


def removed_depth(prev: BookSnapshot, cur: BookSnapshot, *, side: BookSide) -> int:
    """FORMULAS §B6 — depth removed at prices still inside the visible window."""
    if side is BookSide.ASK:
        prev_lv = _levels(prev.ask)
        cur_lv = _levels(cur.ask)
        if not cur_lv:
            return 0
        cur_map = {lv.price: lv.qty for lv in cur_lv}
        amax = cur_lv[-1].price
        return sum(
            max(0, lv.qty - cur_map.get(lv.price, 0)) for lv in prev_lv if lv.price <= amax
        )
    prev_lv = _levels(prev.bid)
    cur_lv = _levels(cur.bid)
    if not cur_lv:
        return 0
    cur_map = {lv.price: lv.qty for lv in cur_lv}
    bmin = cur_lv[-1].price
    return sum(max(0, lv.qty - cur_map.get(lv.price, 0)) for lv in prev_lv if lv.price >= bmin)


def cancellations(
    *,
    removed_bid: int,
    removed_ask: int,
    exec_bid: int,
    exec_ask: int,
) -> tuple[int, int]:
    """FORMULAS §B7 — Cancel = max(0, Removed − Exec)."""
    return max(0, removed_bid - exec_bid), max(0, removed_ask - exec_ask)
