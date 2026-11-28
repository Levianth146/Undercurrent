"""Incremental CONT bar builder — FORMULAS §0.4 / §B (event-time only)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from undercurrent.analytics.book import (
    BookLevel,
    BookSide,
    BookSnapshot,
    cancellations,
    depth_vnd,
    obi,
    ofi_l1_l3,
    removed_depth,
    spread_ticks,
    trade_side_exec,
    wobi,
)
from undercurrent.bars.counters import (
    CounterReset,
    CumulativeCounter,
    ResetRule,
    load_reset_rule,
)
from undercurrent.bars.flags import is_feed_gap_silence, slot_quality_flags
from undercurrent.bars.grid import cont_bar_ends, slot_of
from undercurrent.bars.instruments import InstrumentSpec, spec_for_symbol
from undercurrent.dq.types import Issue


@dataclass(frozen=True, slots=True)
class IntervalIncrements:
    vol: int | None
    val: float | None
    vwap: float | None
    f_buy_val: float | None
    f_sell_val: float | None
    f_buy_vol: int | None
    f_sell_vol: int | None


def interval_increments(
    *,
    prev_cum_vol: int | None,
    prev_cum_val: float | None,
    cur_cum_vol: int | None,
    cur_cum_val: float | None,
    prev_f_buy_vol: int | None,
    prev_f_sell_vol: int | None,
    cur_f_buy_vol: int | None,
    cur_f_sell_vol: int | None,
    last_px: float | None = None,
    multiplier: float = 1.0,
) -> IntervalIncrements:
    """Δ totalTrading*; foreign = ΔforeignVol × VWAP × multiplier (fallback last_px).

    Inputs are two points of the monotone series (§0.4a), so no Δ is negative. A missing
    total volume leaves vol/val unknown; foreign flow is computed on its own.
    """
    dvol: int | None = None
    if prev_cum_vol is not None and cur_cum_vol is not None:
        dvol = cur_cum_vol - prev_cum_vol

    dval: float | None = None
    if dvol is not None:
        if prev_cum_val is not None and cur_cum_val is not None:
            dval = float(cur_cum_val - prev_cum_val)
        elif dvol > 0 and last_px is not None:
            dval = float(dvol) * float(last_px) * float(multiplier)
        elif dvol == 0:
            dval = 0.0

    has_val = prev_cum_val is not None and cur_cum_val is not None
    if dvol is not None and dvol > 0 and has_val and dval is not None:
        vwap: float | None = dval / dvol  # VND per share/contract (cum_val already scaled)
    elif last_px is not None:
        vwap = float(last_px) * float(multiplier)
    else:
        vwap = None

    # Each foreign side on its own: NEO leaves a side NULL until it first trades.
    dfb = (
        cur_f_buy_vol - prev_f_buy_vol
        if prev_f_buy_vol is not None and cur_f_buy_vol is not None
        else None
    )
    dfs = (
        cur_f_sell_vol - prev_f_sell_vol
        if prev_f_sell_vol is not None and cur_f_sell_vol is not None
        else None
    )
    # Foreign in VND: Δvol × (price in instrument units) × multiplier.
    # Prefer last_px (points/VND) so futures do not double-count multiplier already
    # baked into cum_val/VWAP; fall back to VWAP/multiplier when last_px missing.
    if last_px is not None:
        unit_px: float | None = float(last_px)
    elif vwap is not None and multiplier:
        unit_px = float(vwap) / float(multiplier)
    else:
        unit_px = None

    def _value(delta: int | None) -> float | None:
        if delta is None:
            return None
        return 0.0 if unit_px is None else delta * unit_px * float(multiplier)

    fb, fs = _value(dfb), _value(dfs)
    return IntervalIncrements(dvol, dval, vwap, fb, fs, dfb, dfs)


class _Counters:
    """The four cumulative counters of one symbol (§0.4a)."""

    __slots__ = ("f_buy", "f_sell", "val", "vol")

    def __init__(self, rule: ResetRule) -> None:
        self.vol = CumulativeCounter[int](rule)
        self.val = CumulativeCounter[float](rule)
        self.f_buy = CumulativeCounter[int](rule)
        self.f_sell = CumulativeCounter[int](rule)

    def take_all(self) -> None:
        self.vol.take()
        self.val.take()
        self.f_buy.take()
        self.f_sell.take()


@dataclass
class _SymState:
    cum: _Counters
    reset_pending: bool = False
    ever_seen: bool = False
    last_px: float | None = None
    mid_px: float | None = None
    book: BookSnapshot | None = None
    open_interest: int | None = None
    last_ts: datetime | None = None
    market: str = "HOSE"
    tick: float = 100.0
    multiplier: float = 1.0
    foreign_seeded: bool = False  # first non-NULL foreign of session booked as seed
    foreign_seed_buy: int | None = None
    foreign_seed_sell: int | None = None


@dataclass
class BarRow:
    symbol: str
    bar_sec: int
    bar_end: datetime
    session_date: date
    slot: int
    last_px: float | None
    mid_px: float | None
    vol: int | None
    val: float | None
    f_buy_val: float | None
    f_sell_val: float | None
    spread_ticks_twa: float | None
    depth_bid_vnd_twa: float | None
    depth_ask_vnd_twa: float | None
    obi_twa: float | None
    wobi_twa: float | None
    ofi: int | None
    cancel_bid: int | None
    cancel_ask: int | None
    exec_bid: int | None
    exec_ask: int | None
    open_interest: int | None
    n_snapshots: int
    quality_flags: list[str] = field(default_factory=list)
    market: str = "HOSE"
    f_buy_vol: int | None = None  # Δ shares/contracts in bar (not persisted)
    f_sell_vol: int | None = None


def _book_from_quote(q: Any) -> BookSnapshot | None:
    """Build L1–L3 snapshot from F002 quote/future row (`bid_px_1` …)."""
    bids: list[BookLevel] = []
    asks: list[BookLevel] = []
    for i in range(1, 4):
        bp = getattr(q, f"bid_px_{i}", None)
        bq = getattr(q, f"bid_qty_{i}", None)
        ap = getattr(q, f"ask_px_{i}", None)
        aq = getattr(q, f"ask_qty_{i}", None)
        if bp is not None and bq is not None:
            bids.append(BookLevel(float(bp), int(bq)))
        if ap is not None and aq is not None:
            asks.append(BookLevel(float(ap), int(aq)))
    if not bids and not asks:
        return None
    return BookSnapshot(bid=bids, ask=asks)


def _scale_depth(
    dv: tuple[float, float] | None, *, multiplier: float
) -> tuple[float, float] | None:
    if dv is None:
        return None
    return dv[0] * multiplier, dv[1] * multiplier


class BarBuilder:
    """Per-symbol state machine; one CONT grid per market (HOSE / FU)."""

    def __init__(
        self,
        *,
        session_date: date,
        universe: list[str],
        bar_seconds: list[int],
        feed_gap_sec: int,
        symbol_specs: dict[str, InstrumentSpec] | None = None,
        market_rules: dict[str, Any] | None = None,
        reset_rule: ResetRule | None = None,
    ) -> None:
        self._reset_rule = reset_rule or load_reset_rule()
        self._cont_started: set[str] = set()  # markets whose continuous trading has begun
        self.session_date = session_date
        self.universe = list(universe)
        self.bar_seconds = list(bar_seconds)
        self.feed_gap_sec = feed_gap_sec
        self._rules = market_rules
        self._sym: dict[str, _SymState] = {}
        for s in universe:
            sp = (symbol_specs or {}).get(s) or spec_for_symbol(s, config=market_rules)
            self._sym[s] = self._new_state(sp)
        self._last_any: datetime | None = None
        markets = {"HOSE", "FU"}
        self._grids: dict[tuple[str, int], list[datetime]] = {
            (mkt, sec): cont_bar_ends(session_date, bar_sec=sec, market=mkt)
            for mkt in markets
            for sec in bar_seconds
        }
        self._grid_idx = {k: 0 for k in self._grids}
        self._bar_acc: dict[tuple[str, int], dict[str, Any]] = {}
        self.closed: list[BarRow] = []
        self.dq_issues: list[Issue] = []

    def _new_state(self, spec: InstrumentSpec | None = None) -> _SymState:
        st = _SymState(cum=_Counters(self._reset_rule))
        if spec is not None:
            st.market, st.tick, st.multiplier = spec.market, spec.tick, spec.multiplier
        return st

    def _observe_counters(
        self,
        st: _SymState,
        *,
        symbol: str,
        ts: datetime,
        values: tuple[int | None, float | None, int | None, int | None],
    ) -> None:
        """Feed one frame into the monotone series; record confirmed real resets."""
        cum_vol, cum_val, f_buy, f_sell = values
        resets: list[tuple[str, CounterReset | None]] = [
            ("cum_vol", st.cum.vol.observe(cum_vol, ts)),
            ("cum_val", st.cum.val.observe(cum_val, ts)),
            ("f_buy_vol", st.cum.f_buy.observe(f_buy, ts)),
            ("f_sell_vol", st.cum.f_sell.observe(f_sell, ts)),
        ]
        for name, reset in resets:
            if reset is None:
                continue
            # Before continuous trading a reset is part of session start: no bar affected
            if st.market in self._cont_started:
                st.reset_pending = True
            self.dq_issues.append(
                Issue(
                    issue_type="CUM_RESET",
                    severity="WARN",
                    symbol=symbol,
                    session_date=self.session_date,
                    provider="NEO",
                    data_ts=ts,
                    details={
                        "counter": name,
                        "high_water": reset.high_water,
                        "new_value": reset.new_value,
                        "low_frames": reset.low_frames,
                        "low_sec": round(reset.low_sec, 3),
                        "at": ts.isoformat(),
                    },
                )
            )

    def ensure_symbol(self, symbol: str, *, last_px: float | None = None) -> None:
        if symbol in self._sym:
            return
        sp = spec_for_symbol(symbol, last_px=last_px, config=self._rules)
        self.universe.append(symbol)
        self._sym[symbol] = self._new_state(sp)

    def _seed_state(
        self,
        st: _SymState,
        *,
        symbol: str,
        last_px: float | None,
        book: BookSnapshot | None,
        open_interest: int | None,
        ts: datetime,
    ) -> None:
        st.ever_seen = True
        st.last_px = last_px if last_px is not None else st.last_px
        if book is not None and book.bid and book.ask:
            st.mid_px = (book.bid[0].price + book.ask[0].price) / 2.0
        st.book = book if book is not None else st.book
        if open_interest is not None:
            st.open_interest = open_interest
        st.last_ts = ts
        self._last_any = ts
        if last_px is not None:
            sp = spec_for_symbol(symbol, last_px=last_px, config=self._rules)
            st.tick = sp.tick
            st.multiplier = sp.multiplier
            st.market = sp.market

    def _maybe_foreign_seed(
        self,
        st: _SymState,
        *,
        symbol: str,
        ts: datetime,
        f_buy_vol: int | None,
        f_sell_vol: int | None,
        phase_cont: bool,
    ) -> bool:
        """NEO_FIELDS §5.13 — first non-NULL foreign cum is a seed, not a flow."""
        if st.foreign_seeded:
            return False
        if f_buy_vol is None and f_sell_vol is None:
            return False
        # Still unknown on both sides in state → this sighting is the session seed
        if st.cum.f_buy.high is not None or st.cum.f_sell.high is not None:
            return False
        st.foreign_seeded = True
        st.foreign_seed_buy = f_buy_vol
        st.foreign_seed_sell = f_sell_vol
        self.dq_issues.append(
            Issue(
                issue_type="FOREIGN_SEED_LATE",
                severity="INFO",
                symbol=symbol,
                session_date=self.session_date,
                provider="NEO",
                data_ts=ts,
                details={
                    "seed_buy_vol": f_buy_vol,
                    "seed_sell_vol": f_sell_vol,
                    "first_ts": ts.isoformat(),
                },
            )
        )
        if phase_cont:
            for sec in self.bar_seconds:
                key = (symbol, sec)
                acc = self._bar_acc.setdefault(
                    key,
                    {
                        "n": 0,
                        "vol": 0,
                        "val": 0.0,
                        "fb": 0.0,
                        "fs": 0.0,
                        "fb_vol": 0,
                        "fs_vol": 0,
                        "ofi": 0,
                        "eb": 0,
                        "ea": 0,
                        "cb": 0,
                        "ca": 0,
                        "tw": [],
                        "had_trade": False,
                        "cum_reset": False,
                        "foreign_seed": False,
                    },
                )
                acc["foreign_seed"] = True
        return True

    def on_quote(
        self,
        *,
        symbol: str,
        ts: datetime,
        cum_vol: int | None,
        cum_val: float | None,
        f_buy_vol: int | None,
        f_sell_vol: int | None,
        last_px: float | None,
        quote: Any | None = None,
        open_interest: int | None = None,
        phase_cont: bool = True,
    ) -> None:
        self.ensure_symbol(symbol, last_px=last_px)
        self._close_due(ts)
        st = self._sym[symbol]
        book = _book_from_quote(quote) if quote is not None else st.book
        # NULL→value foreign (and first non-NULL cum_*) are seeds — no flow booked
        self._maybe_foreign_seed(
            st,
            symbol=symbol,
            ts=ts,
            f_buy_vol=f_buy_vol,
            f_sell_vol=f_sell_vol,
            phase_cont=phase_cont,
        )
        if phase_cont:
            self._cont_started.add(st.market)
        prev_vol = st.cum.vol.high
        self._observe_counters(
            st, symbol=symbol, ts=ts, values=(cum_vol, cum_val, f_buy_vol, f_sell_vol)
        )
        if not phase_cont:
            # §0.4a: ATO/subscribe is the seed. After the open (lunch) nothing is
            # booked yet, so the next continuous bar picks the change up.
            if st.market not in self._cont_started:
                st.cum.take_all()
            self._seed_state(
                st,
                symbol=symbol,
                last_px=last_px,
                book=book,
                open_interest=open_interest,
                ts=ts,
            )
            return

        prev_book = st.book
        # booked → high of each monotone series; a first value seeds (Δ = 0)
        inc = interval_increments(
            prev_cum_vol=st.cum.vol.booked,
            prev_cum_val=st.cum.val.booked,
            cur_cum_vol=st.cum.vol.high,
            cur_cum_val=st.cum.val.high,
            prev_f_buy_vol=st.cum.f_buy.booked,
            prev_f_sell_vol=st.cum.f_sell.booked,
            cur_f_buy_vol=st.cum.f_buy.high,
            cur_f_sell_vol=st.cum.f_sell.high,
            last_px=last_px if last_px is not None else st.last_px,
            multiplier=st.multiplier,
        )
        st.cum.take_all()
        ofi_v = 0
        eb = ea = cb = ca = 0
        if prev_book is not None and book is not None and st.ever_seen:
            ofi_v = ofi_l1_l3(prev_book, book)
            # volume since the previous frame (§B5), not since the last booked bar
            now_vol = st.cum.vol.high
            dvol = now_vol - prev_vol if now_vol is not None and prev_vol is not None else 0
            if dvol > 0 and last_px is not None and st.last_px is not None:
                eb, ea = trade_side_exec(
                    prev=prev_book,
                    last_px=last_px,
                    prev_last=st.last_px,
                    delta_vol=dvol,
                )
            rb = removed_depth(prev_book, book, side=BookSide.BID)
            ra = removed_depth(prev_book, book, side=BookSide.ASK)
            cb, ca = cancellations(
                removed_bid=rb, removed_ask=ra, exec_bid=eb, exec_ask=ea
            )
        for sec in self.bar_seconds:
            key = (symbol, sec)
            acc = self._bar_acc.setdefault(
                key,
                {
                    "n": 0,
                    "vol": 0,
                    "val": 0.0,
                    "fb": 0.0,
                    "fs": 0.0,
                    "fb_vol": 0,
                    "fs_vol": 0,
                    "ofi": 0,
                    "eb": 0,
                    "ea": 0,
                    "cb": 0,
                    "ca": 0,
                    "tw": [],
                    "had_trade": False,
                    "cum_reset": False,
                    "foreign_seed": False,
                },
            )
            acc["n"] += 1
            if st.reset_pending:
                acc["cum_reset"] = True
            if inc.vol is not None:
                acc["vol"] += inc.vol
                acc["val"] += inc.val or 0.0
                if inc.vol > 0:
                    acc["had_trade"] = True
            acc["fb"] += inc.f_buy_val or 0.0
            acc["fs"] += inc.f_sell_val or 0.0
            acc["fb_vol"] += int(inc.f_buy_vol or 0)
            acc["fs_vol"] += int(inc.f_sell_vol or 0)
            acc["ofi"] += ofi_v
            acc["eb"] += eb
            acc["ea"] += ea
            acc["cb"] += cb
            acc["ca"] += ca
            if book is not None:
                sp = spread_ticks(book, tick_size=st.tick)
                dv = _scale_depth(depth_vnd(book), multiplier=st.multiplier)
                o = obi(book)
                w = wobi(book)
                acc["tw"].append((ts, sp, dv, o, w))

        st.reset_pending = False
        self._seed_state(
            st,
            symbol=symbol,
            last_px=last_px,
            book=book,
            open_interest=open_interest,
            ts=ts,
        )

    def _close_due(self, ts: datetime) -> None:
        for key, grid in self._grids.items():
            idx = self._grid_idx[key]
            while idx < len(grid) and grid[idx] <= ts:
                mkt, sec = key
                self._emit_bar(sec, grid[idx], market=mkt)
                idx += 1
            self._grid_idx[key] = idx

    def finish(self, final_ts: datetime) -> list[BarRow]:
        self._close_due(final_ts)
        # Flush one open grid slot past final_ts when snapshots accrued mid-bar
        # (morning slices often end inside a bar; else foreign/vol Δ would be lost).
        for key, grid in self._grids.items():
            idx = self._grid_idx[key]
            if idx >= len(grid):
                continue
            mkt, sec = key
            has_open = any(
                (acc := self._bar_acc.get((sym, sec))) is not None and int(acc.get("n") or 0) > 0
                for sym, st in self._sym.items()
                if st.market == mkt
            )
            if has_open and grid[idx] > final_ts:
                # Window extends past last event → PARTIAL
                self._emit_bar(sec, grid[idx], market=mkt, partial=True)
                self._grid_idx[key] = idx + 1
        return self.closed

    def _emit_bar(
        self, bar_sec: int, bar_end: datetime, *, market: str, partial: bool = False
    ) -> None:
        feed_gap = is_feed_gap_silence(
            last_any_symbol_ts=self._last_any,
            bar_end=bar_end,
            feed_gap_sec=self.feed_gap_sec,
        )
        for symbol in self.universe:
            st = self._sym.get(symbol) or self._sym.setdefault(symbol, self._new_state())
            if st.market != market:
                continue
            key = (symbol, bar_sec)
            acc = self._bar_acc.pop(key, None)
            n = int(acc["n"]) if acc else 0
            had_trade = bool(acc and acc["had_trade"])
            flags = slot_quality_flags(
                ever_seen=st.ever_seen,
                had_trade=had_trade,
                feed_gap=feed_gap and not had_trade,
                partial=partial,
            )
            if acc and acc["cum_reset"]:
                flags = [*flags, "CUM_RESET"]
            if acc and acc.get("foreign_seed") and "FOREIGN_SEED" not in flags:
                flags = [*flags, "FOREIGN_SEED"]
            sp_twa = db_twa = da_twa = o_twa = w_twa = None
            if acc and acc["tw"]:
                tw: list[Any] = acc["tw"]
                wsum = 0.0
                sp_s = db_s = da_s = o_s = w_s = 0.0
                for i, (t0, sp, dv, o, w) in enumerate(tw):
                    t1 = tw[i + 1][0] if i + 1 < len(tw) else bar_end
                    wt = max(0.0, (min(t1, bar_end) - t0).total_seconds())
                    if wt <= 0:
                        continue
                    wsum += wt
                    if sp is not None:
                        sp_s += sp * wt
                    if dv is not None:
                        db_s += dv[0] * wt
                        da_s += dv[1] * wt
                    if o is not None:
                        o_s += o * wt
                    if w is not None:
                        w_s += w * wt
                if wsum > 0:
                    sp_twa = sp_s / wsum if sp_s else None
                    db_twa = db_s / wsum
                    da_twa = da_s / wsum
                    o_twa = o_s / wsum
                    w_twa = w_s / wsum
            vol = None if (acc and acc["cum_reset"]) else (int(acc["vol"]) if acc else 0)
            val = None if (acc and acc["cum_reset"]) else (float(acc["val"]) if acc else 0.0)
            fb = None if (acc and acc["cum_reset"]) else (float(acc["fb"]) if acc else 0.0)
            fs = None if (acc and acc["cum_reset"]) else (float(acc["fs"]) if acc else 0.0)
            fb_vol = None if (acc and acc["cum_reset"]) else (int(acc["fb_vol"]) if acc else 0)
            fs_vol = None if (acc and acc["cum_reset"]) else (int(acc["fs_vol"]) if acc else 0)
            if not st.ever_seen:
                vol = val = fb = fs = fb_vol = fs_vol = None
            self.closed.append(
                BarRow(
                    symbol=symbol,
                    bar_sec=bar_sec,
                    bar_end=bar_end,
                    session_date=self.session_date,
                    slot=slot_of(bar_end, market=market),
                    last_px=st.last_px,
                    mid_px=st.mid_px,
                    vol=vol,
                    val=val,
                    f_buy_val=fb,
                    f_sell_val=fs,
                    spread_ticks_twa=sp_twa,
                    depth_bid_vnd_twa=db_twa,
                    depth_ask_vnd_twa=da_twa,
                    obi_twa=o_twa,
                    wobi_twa=w_twa,
                    ofi=int(acc["ofi"]) if acc else 0,
                    cancel_bid=int(acc["cb"]) if acc else 0,
                    cancel_ask=int(acc["ca"]) if acc else 0,
                    exec_bid=int(acc["eb"]) if acc else 0,
                    exec_ask=int(acc["ea"]) if acc else 0,
                    open_interest=st.open_interest,
                    n_snapshots=n,
                    quality_flags=flags,
                    market=market,
                    f_buy_vol=fb_vol,
                    f_sell_vol=fs_vol,
                )
            )
