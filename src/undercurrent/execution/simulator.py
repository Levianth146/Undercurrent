"""FORMULAS §S1–§S1c — simulated order fills on accepted CONT intervals."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from undercurrent.analytics.book import BookLevel, BookSnapshot, net_cancel
from undercurrent.market_rules import is_continuous_phase, round_lot

Side = Literal["BUY", "SELL"]
OrderStatus = Literal["REJECTED", "WORKING", "FILLED", "PARTIAL_EOD", "CANCELLED"]


@dataclass(frozen=True, slots=True)
class SimLevel:
    price: Decimal
    qty: int


@dataclass
class VirtualSideBook:
    """Opposite-side depth for fill walks; depleted by own fills."""

    levels: list[SimLevel] = field(default_factory=list)  # best first

    def copy(self) -> VirtualSideBook:
        return VirtualSideBook(levels=[SimLevel(lv.price, lv.qty) for lv in self.levels])

    @classmethod
    def from_snapshot(cls, snap: BookSnapshot, *, side: Side) -> VirtualSideBook:
        levels = snap.ask if side == "BUY" else snap.bid
        return cls(
            levels=[SimLevel(price=Decimal(str(lv.price)), qty=int(lv.qty)) for lv in levels[:3]]
        )


@dataclass
class IntervalContext:
    t0: datetime
    t1: datetime
    delta_v: int
    phase: str | None
    snap0: BookSnapshot
    snap1: BookSnapshot
    exec_at_price: dict[Decimal, int] = field(default_factory=dict)
    bronze_ref: str | None = None
    payload_hash: str | None = None


@dataclass
class FillSlice:
    ts: datetime
    px: Decimal
    qty: int
    fee_vnd: Decimal
    bronze_ref: str | None = None
    payload_hash: str | None = None


@dataclass(frozen=True, slots=True)
class RefusedSlice:
    """One phantom-refused level touch during an interval (FORMULAS §S1)."""

    ts: datetime
    price: Decimal
    qty: int
    vnd: Decimal


@dataclass(frozen=True, slots=True)
class PullWindow:
    """F005 §B8 PULL event window for phantom split matching."""

    symbol: str
    side: str  # ASK | BID (book side)
    price: Decimal
    t0: datetime
    t1: datetime


@dataclass
class SimOrderState:
    order_id: int
    symbol: str
    side: Side
    qty: int
    limit_px: Decimal | None
    rho: float
    arrival_ts: datetime
    status: OrderStatus
    research_mode: bool = False
    gate_overall: str | None = None
    # Pretrade impact band [κ=0.5, κ=1.0] → TCA forecast_impact_bps
    forecast_impact_bps: tuple[float, float] | None = None
    filled_qty: int = 0
    phantom_refused_qty: int = 0
    phantom_refused_vnd: Decimal = Decimal(0)
    refused_at_pull_qty: int = 0
    refused_at_pull_vnd: Decimal = Decimal(0)
    refused_cancel_qty: int = 0
    refused_cancel_vnd: Decimal = Decimal(0)
    refused_slices: list[RefusedSlice] = field(default_factory=list)
    reserve_cash_vnd: Decimal = Decimal(0)
    reserve_qty: int = 0
    reserve_initial_cash: Decimal = Decimal(0)
    reserve_initial_qty: int = 0
    ceil_px: Decimal | None = None
    floor_px: Decimal | None = None
    book: VirtualSideBook | None = None
    fills: list[FillSlice] = field(default_factory=list)
    decision_ts: datetime | None = None
    # FORMULAS §S3 — mid of accepted book at decision / arrival
    p_dec: Decimal | None = None
    p_arr: Decimal | None = None
    # FORMULAS §S1 — accumulates ρ·ΔV across intervals; lot fills debit it
    part_credit: float = 0.0

    @property
    def q_rem(self) -> int:
        return max(0, self.qty - self.filled_qty)


def mid_from_book(snap: BookSnapshot) -> Decimal:
    """FORMULAS §S3 — mid = (bid1 + ask1) / 2 when both sides present."""
    if snap.bid and snap.ask:
        return (
            Decimal(str(snap.bid[0].price)) + Decimal(str(snap.ask[0].price))
        ) / Decimal(2)
    if snap.ask:
        return Decimal(str(snap.ask[0].price))
    if snap.bid:
        return Decimal(str(snap.bid[0].price))
    return Decimal(0)


def delta_v_market(*, cum0: int, cum1: int) -> int:
    """FORMULAS §S1 — ΔV_market_t = max(0, Δcum_vol) between accepted snaps."""
    return max(0, int(cum1) - int(cum0))


def fillable_at_level(
    *,
    qty0: int,
    qty1: int | None,
    exec_sum: int,
    outside_window: bool = False,
) -> tuple[int, int]:
    """Return (fillable, phantom_refused) using FORMULAS §S1 / §B6 / §B8.

    Outside the visible window (§B6): not phantom — only market exec is fillable.
    Inside window: fillable ≤ still-present + executed; NetCancel remainder is phantom.
    """
    if outside_window:
        fillable = max(0, min(int(qty0), int(exec_sum)))
        return fillable, 0
    q1 = 0 if qty1 is None else int(qty1)
    nc = max(0, net_cancel(qty0=qty0, qty_t1=q1, exec_sum=int(exec_sum)))
    fillable = max(0, int(qty0) - nc)
    return fillable, nc


def book_side_for_order(side: Side) -> str:
    """BUY walks ASK; SELL walks BID."""
    return "ASK" if side == "BUY" else "BID"


def _price_eq(a: Decimal | float, b: Decimal | float) -> bool:
    return abs(float(a) - float(b)) < 1e-6


def pull_windows_from_events(events: list[dict[str, Any]]) -> list[PullWindow]:
    """Build PullWindow list from F005 book_event dicts (kind=PULL)."""
    from datetime import datetime as _dt

    out: list[PullWindow] = []
    for e in events:
        if e.get("kind") != "PULL":
            continue
        details = e.get("details") or {}
        t0 = details.get("t0")
        t1 = details.get("t1")
        if isinstance(t0, str):
            t0 = _dt.fromisoformat(t0)
        if isinstance(t1, str):
            t1 = _dt.fromisoformat(t1)
        if t0 is None or t1 is None:
            continue
        out.append(
            PullWindow(
                symbol=str(e.get("symbol") or "").upper(),
                side=str(e.get("side") or "").upper(),
                price=Decimal(str(e.get("price"))),
                t0=t0,
                t1=t1,
            )
        )
    return out


def classify_refused_slices(
    slices: list[RefusedSlice],
    *,
    symbol: str,
    order_side: Side,
    pulls: list[PullWindow],
) -> tuple[int, Decimal, int, Decimal]:
    """Split refused slices into (at_pull_qty, at_pull_vnd, cancel_qty, cancel_vnd)."""
    book_side = book_side_for_order(order_side)
    sym = symbol.upper()
    pull_q = 0
    pull_v = Decimal(0)
    cancel_q = 0
    cancel_v = Decimal(0)
    for sl in slices:
        at_pull = False
        for pw in pulls:
            if pw.symbol.upper() != sym:
                continue
            if pw.side.upper() != book_side:
                continue
            if not _price_eq(pw.price, sl.price):
                continue
            if pw.t0 < sl.ts <= pw.t1:
                at_pull = True
                break
        if at_pull:
            pull_q += sl.qty
            pull_v += sl.vnd
        else:
            cancel_q += sl.qty
            cancel_v += sl.vnd
    return pull_q, pull_v, cancel_q, cancel_v


def finalize_phantom_split(
    order: SimOrderState, pulls: list[PullWindow] | None = None
) -> None:
    """FORMULAS §S1 — set refused_at_pull / refused_cancel from slices + pulls."""
    pulls = pulls or []
    if order.refused_slices:
        pq, pv, cq, cv = classify_refused_slices(
            order.refused_slices,
            symbol=order.symbol,
            order_side=order.side,
            pulls=pulls,
        )
        order.refused_at_pull_qty = pq
        order.refused_at_pull_vnd = pv
        order.refused_cancel_qty = cq
        order.refused_cancel_vnd = cv
    else:
        # No per-level detail: entire total is cancel (compat)
        order.refused_at_pull_qty = 0
        order.refused_at_pull_vnd = Decimal(0)
        order.refused_cancel_qty = order.phantom_refused_qty
        order.refused_cancel_vnd = order.phantom_refused_vnd


def guarded_walk_qty(
    book: VirtualSideBook,
    *,
    side: Side,
    snap1: BookSnapshot,
    exec_at_price: dict[Decimal, int],
    limit_px: Decimal | None,
    ceil_px: Decimal | None,
    floor_px: Decimal | None,
    want: int,
) -> tuple[list[tuple[Decimal, int]], int, Decimal, list[tuple[Decimal, int, Decimal]]]:
    """Walk book with phantom guard.

    Returns (fills, phantom_qty, phantom_vnd, refused_parts[(px, qty, vnd)]).
    FORMULAS §S1 + §B6: absent-outside-window is not phantom; counted refused
    qty is ``min(refused, remaining need)`` at each level.
    """
    from undercurrent.analytics.book import BookSide, level_qty_in_window

    rem = want
    out: list[tuple[Decimal, int]] = []
    phantom_q = 0
    phantom_vnd = Decimal(0)
    refused_parts: list[tuple[Decimal, int, Decimal]] = []
    book_side = BookSide.ASK if side == "BUY" else BookSide.BID
    for lv in book.levels:
        if rem <= 0:
            break
        px = lv.price
        if side == "BUY":
            if limit_px is not None and px > limit_px:
                break
            if ceil_px is not None and px > ceil_px:
                break
        else:
            if limit_px is not None and px < limit_px:
                break
            if floor_px is not None and px < floor_px:
                break
        q_win = level_qty_in_window(snap1, side=book_side, price=float(px))
        outside = q_win is None
        qty1_in: int | None = None if outside else int(q_win or 0)
        fillable, refused = fillable_at_level(
            qty0=lv.qty,
            qty1=qty1_in,
            exec_sum=int(exec_at_price.get(px, 0)),
            outside_window=outside,
        )
        # Count only the refused qty that would have competed for our remaining need
        counted = min(int(refused), rem)
        if counted > 0:
            vnd = Decimal(counted) * px
            phantom_q += counted
            phantom_vnd += vnd
            refused_parts.append((px, counted, vnd))
        take = min(rem, fillable, lv.qty)
        take = round_lot(take)
        if take <= 0:
            continue
        out.append((px, take))
        rem -= take
    return out, phantom_q, phantom_vnd, refused_parts


def deplete_book(book: VirtualSideBook, fills: list[tuple[Decimal, int]]) -> None:
    by_px = {px: q for px, q in fills}
    new_levels: list[SimLevel] = []
    for lv in book.levels:
        taken = int(by_px.get(lv.price, 0))
        left = lv.qty - taken
        if left > 0:
            new_levels.append(SimLevel(price=lv.price, qty=left))
    book.levels = new_levels


def p_hat_hi(*, mid_dec: Decimal, side: Side, i_hi_bps: float) -> Decimal:
    """FORMULAS §S1b — P̂_hi = mid_dec · (1 + s·I_hi/1e4); never P_ref."""
    s = Decimal(1) if side == "BUY" else Decimal(-1)
    return mid_dec * (Decimal(1) + s * Decimal(str(i_hi_bps)) / Decimal(10000))


def buy_reserve_vnd(*, qty: int, p_hat: Decimal, fee_rate: float) -> Decimal:
    return Decimal(qty) * p_hat * (Decimal(1) + Decimal(str(fee_rate)))


@dataclass
class SymbolBookPool:
    """Shared virtual book + accumulating ρ_portfolio credit for user orders."""

    book: VirtualSideBook | None = None
    rho_portfolio_credit: float = 0.0

    def reset_interval(self, book: VirtualSideBook, *, credit: float) -> None:
        self.book = book
        self.rho_portfolio_credit = max(0.0, float(credit))


def participation_room(
    *,
    order_rho: float,
    delta_v: int,
    shared_budget_rem: int | None,
) -> int:
    """Legacy per-interval room (tests); prefer credit path in advance_order_on_interval."""
    own = int(order_rho * delta_v)
    if shared_budget_rem is None:
        return max(0, own)
    return max(0, min(own, shared_budget_rem))


def credit_lot_allowance(
    *,
    order_credit: float,
    shared_credit: float | None,
    q_rem: int,
) -> int:
    """FORMULAS §S1 — lot-rounded fill size from accumulated credits."""
    avail = float(order_credit)
    if shared_credit is not None:
        avail = min(avail, float(shared_credit))
    return min(int(q_rem), round_lot(int(avail)))


def advance_order_on_interval(
    order: SimOrderState,
    ctx: IntervalContext,
    *,
    fee_rate: float,
    tax_rate: float = 0.0,
    pool: SymbolBookPool | None = None,
) -> FillSlice | None:
    """Apply one accepted CONT interval to a WORKING order. Returns fill or None."""
    if order.status != "WORKING":
        return None
    if not is_continuous_phase(ctx.phase):
        return None
    if order.q_rem <= 0:
        return None

    # FORMULAS §S1 — accumulate ρ·ΔV credit (lot starvation fix)
    order.part_credit += float(order.rho) * float(ctx.delta_v)

    book: VirtualSideBook
    if order.research_mode or pool is None:
        if order.book is None:
            order.book = VirtualSideBook.from_snapshot(ctx.snap0, side=order.side)
        assert order.book is not None
        book = order.book
        shared_cred: float | None = None
    else:
        if pool.book is None:
            pool.reset_interval(
                VirtualSideBook.from_snapshot(ctx.snap0, side=order.side),
                credit=0.0,
            )
        assert pool.book is not None
        book = pool.book
        shared_cred = pool.rho_portfolio_credit

    want = credit_lot_allowance(
        order_credit=order.part_credit,
        shared_credit=shared_cred,
        q_rem=order.q_rem,
    )
    if want <= 0:
        return None

    level_fills, phant_q, phant_vnd, refused_parts = guarded_walk_qty(
        book,
        side=order.side,
        snap1=ctx.snap1,
        exec_at_price=ctx.exec_at_price,
        limit_px=order.limit_px,
        ceil_px=order.ceil_px,
        floor_px=order.floor_px,
        want=want,
    )
    order.phantom_refused_qty += phant_q
    order.phantom_refused_vnd += phant_vnd
    for px, rq, rv in refused_parts:
        order.refused_slices.append(
            RefusedSlice(ts=ctx.t1, price=px, qty=rq, vnd=rv)
        )
    # Provisional: all cancel until finalize_phantom_split(pulls)
    order.refused_cancel_qty = order.phantom_refused_qty - order.refused_at_pull_qty
    order.refused_cancel_vnd = order.phantom_refused_vnd - order.refused_at_pull_vnd
    if not level_fills:
        return None

    deplete_book(book, level_fills)
    qty = sum(q for _, q in level_fills)
    order.part_credit = max(0.0, order.part_credit - float(qty))
    if pool is not None and not order.research_mode and pool.book is not None:
        pool.rho_portfolio_credit = max(0.0, pool.rho_portfolio_credit - float(qty))

    notional = sum((px * Decimal(q) for px, q in level_fills), Decimal(0))
    vwap = notional / Decimal(qty)
    fee = notional * Decimal(str(fee_rate))
    if order.side == "SELL":
        fee += notional * Decimal(str(tax_rate))
    slice_ = FillSlice(
        ts=ctx.t1,
        px=vwap,
        qty=qty,
        fee_vnd=fee,
        bronze_ref=ctx.bronze_ref,
        payload_hash=ctx.payload_hash,
    )
    order.fills.append(slice_)
    order.filled_qty += qty
    if order.qty > 0 and order.reserve_initial_cash > 0:
        order.reserve_cash_vnd = order.reserve_initial_cash * (
            Decimal(1) - Decimal(order.filled_qty) / Decimal(order.qty)
        )
    if order.qty > 0 and order.reserve_initial_qty > 0:
        order.reserve_qty = int(
            order.reserve_initial_qty
            * (1 - order.filled_qty / order.qty)
        )
    if order.filled_qty >= order.qty:
        order.status = "FILLED"
        order.reserve_cash_vnd = Decimal(0)
        order.reserve_qty = 0
    return slice_


def end_session(order: SimOrderState) -> None:
    """FORMULAS §S1 — remaining → PARTIAL_EOD; release unused reserve."""
    if order.status != "WORKING":
        return
    order.status = "PARTIAL_EOD"
    order.reserve_cash_vnd = Decimal(0)
    order.reserve_qty = 0


def cancel_order(order: SimOrderState) -> None:
    if order.status != "WORKING":
        return
    order.status = "CANCELLED"
    order.reserve_cash_vnd = Decimal(0)
    order.reserve_qty = 0


def allocate_user_orders(
    orders: list[SimOrderState],
    ctx: IntervalContext,
    *,
    rho_portfolio: float,
    fee_rate: float,
    tax_rate: float = 0.0,
    portfolio_credit: float = 0.0,
) -> tuple[list[FillSlice], float]:
    """Same-side user orders: shared book + accumulating ρ_portfolio credit.

    Returns (fills, remaining portfolio_credit) for the caller to carry across intervals.
    """
    working = [o for o in orders if o.status == "WORKING" and not o.research_mode]
    if not working:
        # Still accumulate unused portfolio credit for this interval
        return [], float(portfolio_credit) + float(rho_portfolio) * float(ctx.delta_v)
    working.sort(key=lambda o: (o.arrival_ts, o.order_id))
    side = working[0].side
    pool = SymbolBookPool()
    pool.reset_interval(
        VirtualSideBook.from_snapshot(ctx.snap0, side=side),
        credit=float(portfolio_credit) + float(rho_portfolio) * float(ctx.delta_v),
    )
    out: list[FillSlice] = []
    for o in working:
        if o.side != side:
            continue
        sl = advance_order_on_interval(
            o, ctx, fee_rate=fee_rate, tax_rate=tax_rate, pool=pool
        )
        if sl is not None:
            out.append(sl)
    return out, pool.rho_portfolio_credit


def snap_from_levels(
    *,
    bid: list[tuple[float, int]],
    ask: list[tuple[float, int]],
) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(price=p, qty=q) for p, q in bid],
        ask=[BookLevel(price=p, qty=q) for p, q in ask],
    )


__all__ = [
    "FillSlice",
    "IntervalContext",
    "PullWindow",
    "RefusedSlice",
    "SimOrderState",
    "SymbolBookPool",
    "VirtualSideBook",
    "advance_order_on_interval",
    "allocate_user_orders",
    "book_side_for_order",
    "buy_reserve_vnd",
    "cancel_order",
    "classify_refused_slices",
    "credit_lot_allowance",
    "delta_v_market",
    "end_session",
    "fillable_at_level",
    "finalize_phantom_split",
    "guarded_walk_qty",
    "mid_from_book",
    "p_hat_hi",
    "participation_room",
    "pull_windows_from_events",
    "snap_from_levels",
]
