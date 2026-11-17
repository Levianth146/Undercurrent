"""FORMULAS §S1–§S1c — simulated order fills on accepted CONT intervals."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Literal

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
    filled_qty: int = 0
    phantom_refused_qty: int = 0
    phantom_refused_vnd: Decimal = Decimal(0)
    reserve_cash_vnd: Decimal = Decimal(0)
    reserve_qty: int = 0
    reserve_initial_cash: Decimal = Decimal(0)
    reserve_initial_qty: int = 0
    ceil_px: Decimal | None = None
    floor_px: Decimal | None = None
    book: VirtualSideBook | None = None
    fills: list[FillSlice] = field(default_factory=list)

    @property
    def q_rem(self) -> int:
        return max(0, self.qty - self.filled_qty)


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
) -> tuple[list[tuple[Decimal, int]], int, Decimal]:
    """Walk book with phantom guard. Returns (fills at levels), phantom_qty, phantom_vnd.

    FORMULAS §S1 + §B6: absent-outside-window is not phantom; counted refused
    qty is ``min(refused, remaining need)`` at each level.
    """
    from undercurrent.analytics.book import BookSide, level_qty_in_window

    rem = want
    out: list[tuple[Decimal, int]] = []
    phantom_q = 0
    phantom_vnd = Decimal(0)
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
            phantom_q += counted
            phantom_vnd += Decimal(counted) * px
        take = min(rem, fillable, lv.qty)
        take = round_lot(take)
        if take <= 0:
            continue
        out.append((px, take))
        rem -= take
    return out, phantom_q, phantom_vnd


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
    """Shared virtual book + ρ_portfolio budget for user orders on one symbol."""

    book: VirtualSideBook | None = None
    rho_portfolio_budget: int = 0

    def reset_interval(self, book: VirtualSideBook, *, budget: int) -> None:
        self.book = book
        self.rho_portfolio_budget = max(0, budget)


def participation_room(
    *,
    order_rho: float,
    delta_v: int,
    shared_budget_rem: int | None,
) -> int:
    own = int(order_rho * delta_v)
    if shared_budget_rem is None:
        return max(0, own)
    return max(0, min(own, shared_budget_rem))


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

    book: VirtualSideBook
    if order.research_mode or pool is None:
        if order.book is None:
            order.book = VirtualSideBook.from_snapshot(ctx.snap0, side=order.side)
        assert order.book is not None
        book = order.book
        shared_rem: int | None = None
    else:
        if pool.book is None:
            pool.reset_interval(
                VirtualSideBook.from_snapshot(ctx.snap0, side=order.side),
                budget=0,  # caller sets budget before allocation loop
            )
        assert pool.book is not None
        book = pool.book
        shared_rem = pool.rho_portfolio_budget

    room = participation_room(
        order_rho=order.rho, delta_v=ctx.delta_v, shared_budget_rem=shared_rem
    )
    want = min(order.q_rem, room)
    want = round_lot(want)
    if want <= 0:
        return None

    level_fills, phant_q, phant_vnd = guarded_walk_qty(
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
    if not level_fills:
        return None

    deplete_book(book, level_fills)
    if pool is not None and not order.research_mode and pool.book is not None:
        filled_here = sum(q for _, q in level_fills)
        pool.rho_portfolio_budget = max(0, pool.rho_portfolio_budget - filled_here)

    qty = sum(q for _, q in level_fills)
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
) -> list[FillSlice]:
    """Same-side user orders: shared book + ρ_portfolio budget by (arrival_ts, order_id)."""
    working = [o for o in orders if o.status == "WORKING" and not o.research_mode]
    if not working:
        return []
    working.sort(key=lambda o: (o.arrival_ts, o.order_id))
    side = working[0].side
    pool = SymbolBookPool()
    pool.reset_interval(
        VirtualSideBook.from_snapshot(ctx.snap0, side=side),
        budget=int(rho_portfolio * ctx.delta_v),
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
    return out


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
    "SimOrderState",
    "SymbolBookPool",
    "VirtualSideBook",
    "advance_order_on_interval",
    "allocate_user_orders",
    "buy_reserve_vnd",
    "cancel_order",
    "delta_v_market",
    "end_session",
    "fillable_at_level",
    "guarded_walk_qty",
    "p_hat_hi",
    "participation_room",
    "snap_from_levels",
]
