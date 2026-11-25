"""FORMULAS §C — pretrade assembly, §C6 gate, §C6b validation, audit record."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.engine import Connection

from undercurrent.execution.book_freshness import FeedHealth, is_stale_book_asof
from undercurrent.execution.impact import (
    LOT,
    BookLevel,
    EvProfile,
    build_ev_profile,
    lot_round_quantity,
    schedule,
    sqrt_impact,
    walk_book,
)
from undercurrent.risk.concentration import hhi, top_k, weights
from undercurrent.risk.liquidity import liquidity_days
from undercurrent.risk.portfolio import PortfolioView

Severity = Literal["PASS", "WARN", "REJECT"]
_SEV_RANK = {"PASS": 0, "WARN": 1, "REJECT": 2}
_TICKER_RE = re.compile(r"^[A-Z0-9]{3,10}$")


class WarnReject(BaseModel):
    warn: float
    reject: float


class LimitsConfig(BaseModel):
    participation_rate: float = 0.10
    rho_portfolio: float = 0.10  # FORMULAS ρ_portfolio — shared user budget
    order_notional_max_vnd: WarnReject
    participation_adv: WarnReject
    post_trade_weight: WarnReject
    post_trade_hhi: WarnReject
    post_trade_top3: WarnReject
    liquidity_days: WarnReject
    impact_kappa: list[float] = Field(default_factory=lambda: [0.5, 1.0])
    restricted_symbols: list[str] = Field(default_factory=list)


class FeesConfig(BaseModel):
    buy_fee_rate: float = 0.0015
    sell_fee_rate: float = 0.0015
    sell_tax_rate: float = 0.001


def load_limits(path: Path | str) -> LimitsConfig:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    try:
        return LimitsConfig.model_validate(raw)
    except ValidationError as e:
        msg = f"invalid limits config {path}: {e}"
        raise ValueError(msg) from e


def load_fees(path: Path | str) -> FeesConfig:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    try:
        return FeesConfig.model_validate(raw)
    except ValidationError as e:
        msg = f"invalid fees config {path}: {e}"
        raise ValueError(msg) from e


class PretradeError(Exception):
    """FORMULAS §C6b structured error (no §C7)."""

    def __init__(
        self,
        code: str,
        field: str,
        message: str,
        *,
        reason: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.field = field
        self.message = message
        self.reason = reason

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "code": self.code,
            "field": self.field,
            "message": self.message,
        }
        if self.reason is not None:
            d["reason"] = self.reason
        return d



@dataclass(frozen=True, slots=True)
class LimitCheck:
    name: str
    severity: Severity
    measured: Any
    threshold: Any
    reason: str


@dataclass(frozen=True, slots=True)
class BookSnapshot:
    exchange_ts: datetime
    recv_ts: datetime
    phase: str
    bids: tuple[BookLevel, ...]
    asks: tuple[BookLevel, ...]
    ceil_px: Decimal | None
    floor_px: Decimal | None
    bronze_ref: str | None = None
    # Latest RECEIVED confirmation ≤ as_of (includes F002 byte-identical
    # frames that were dedup-suppressed; excludes STALE_REGRESS/STALE_BOOK).
    last_recv_ts: datetime | None = None


@dataclass(frozen=True, slots=True)
class IntegrityContext:
    available: bool = True
    visible_depth_unreliable: bool = False
    # §B8 wall at t0 vs NetCancel (FORMULAS §C6a)
    wall_qty_t0: int = 0
    wall_vnd_t0: Decimal = Decimal(0)
    net_cancelled_qty: int = 0
    net_cancelled_vnd: Decimal = Decimal(0)
    # §C6a aliases: pulled ≡ NetCancel
    pulled_qty: int = 0
    pulled_vnd: Decimal = Decimal(0)
    thin_book: bool = False
    active_liquidity_trap: bool = False
    median_tau_lb: float | None = None


@dataclass(frozen=True, slots=True)
class PretradeResult:
    Q: int
    Q_vis: int
    pct_vis: float
    VWAP_vis: Decimal | None
    cost_vis_bps: float | None
    impact_bps: tuple[float, float]
    cost_vnd: tuple[Decimal, Decimal]
    minutes: int | None
    days: float | None
    flags: list[str]
    checks: list[LimitCheck]
    overall: Severity
    inputs_echo: dict[str, Any]
    data_as_of: str
    source: str
    history_source: str
    integrity: dict[str, Any]
    result_hash: str
    config_hash: str
    walk_levels: tuple[tuple[Decimal, int, int], ...] = ()


def _dec(x: Any) -> Decimal:
    if isinstance(x, Decimal):
        return x
    return Decimal(str(x))


def _vnd_int_str(x: Decimal | float | int) -> str:
    """Integer VND string (no trailing .00) for §C7 money fields."""
    d = x if isinstance(x, Decimal) else Decimal(str(x))
    return str(int(d.quantize(Decimal("1"), rounding=ROUND_HALF_UP)))


def validate_request(
    *,
    symbol: str,
    side: str,
    notional_vnd: Decimal | None,
    quantity: int | None,
    universe: Sequence[str] | None = None,
    is_future: bool | None = None,
) -> None:
    """FORMULAS §C6b — raise PretradeError; no §C7."""
    sym = (symbol or "").strip().upper()
    if not _TICKER_RE.match(sym):
        raise PretradeError("INVALID_INPUT", "symbol", "malformed ticker")
    side_u = (side or "").strip().upper()
    if side_u not in {"BUY", "SELL"}:
        raise PretradeError("INVALID_INPUT", "side", "side must be BUY or SELL")
    has_n = notional_vnd is not None
    has_q = quantity is not None
    if has_n == has_q:
        raise PretradeError(
            "INVALID_INPUT",
            "notional_vnd" if has_n else "notional_vnd",
            "exactly one of notional_vnd or quantity required",
        )
    if has_n and notional_vnd is not None and notional_vnd <= 0:
        raise PretradeError("INVALID_INPUT", "notional_vnd", "notional must be > 0")
    if has_q:
        assert quantity is not None
        if quantity <= 0 or quantity % LOT != 0:
            raise PretradeError(
                "INVALID_INPUT",
                "quantity",
                "quantity must be a positive multiple of 100",
            )
    fut = is_future
    if fut is None and universe is not None:
        # heuristic: VN30F* style
        fut = sym.startswith("VN30F") or sym.endswith("F1M")
    if fut:
        raise PretradeError(
            "UNSUPPORTED_SYMBOL",
            "symbol",
            "futures are out of scope for pre-trade",
            reason="FUTURES_OUT_OF_SCOPE",
        )
    if universe is not None and sym not in {u.upper() for u in universe}:
        raise PretradeError(
            "UNSUPPORTED_SYMBOL",
            "symbol",
            "ticker not in as_of day's universe",
            reason="NOT_IN_UNIVERSE",
        )


def config_hash(limits: LimitsConfig, fees: FeesConfig, portfolio_id: str) -> str:
    payload = {
        "limits": limits.model_dump(mode="json"),
        "fees": fees.model_dump(mode="json"),
        "portfolio": portfolio_id,
    }
    blob = json.dumps(payload, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def result_hash_of(payload: Mapping[str, Any]) -> str:
    blob = json.dumps(payload, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()


def _wr(measured: float, band: WarnReject, *, higher_worse: bool = True) -> Severity:
    if higher_worse:
        if measured >= band.reject:
            return "REJECT"
        if measured >= band.warn:
            return "WARN"
        return "PASS"
    if measured <= band.reject:
        return "REJECT"
    if measured <= band.warn:
        return "WARN"
    return "PASS"


def _worst(checks: Sequence[LimitCheck]) -> Severity:
    return max((c.severity for c in checks), key=lambda s: _SEV_RANK[s], default="PASS")


def _check(
    name: str,
    severity: Severity,
    measured: Any,
    threshold: Any,
    reason: str,
) -> LimitCheck:
    return LimitCheck(
        name=name, severity=severity, measured=measured, threshold=threshold, reason=reason
    )


@dataclass(frozen=True, slots=True)
class PostTradeWeightInputs:
    """FORMULAS §C6 — post-trade concentration inputs (weight / HHI / Top3)."""

    post_qty: int
    weight: float
    weights_map: dict[str, float]
    cash_after: Decimal
    positions_vnd: dict[str, Decimal]


def post_trade_weight_inputs(
    *,
    portfolio: PortfolioView,
    symbol: str,
    side: Literal["BUY", "SELL"],
    Q: int,
    mid: Decimal,
    marks: Mapping[str, Decimal] | None,
    p_hat: Decimal,
    fee_rate: Decimal,
) -> PostTradeWeightInputs:
    """FORMULAS §C6 — existing settled+unsettled + working BUY qty + new Q; per-name marks."""
    sym = symbol.upper()
    working = portfolio.working_buy_qty(sym)
    base = portfolio.qty(sym) + working
    post_q = base + Q if side == "BUY" else max(0, base - Q)

    mark_map: dict[str, Decimal] = {}
    if marks:
        for mk, mv in marks.items():
            mark_map[str(mk).upper()] = Decimal(str(mv))
    mark_map[sym] = mid  # traded name always at order mid

    positions: dict[str, Decimal] = {}
    seen = False
    for h in portfolio.holdings:
        key = h.symbol.upper()
        q = post_q if key == sym else (h.settled_qty + h.unsettled_qty)
        px = mid if key == sym else mark_map.get(key)
        if px is None or q <= 0:
            continue
        positions[h.symbol] = Decimal(q) * px
        if key == sym:
            seen = True
    if not seen and post_q > 0:
        positions[symbol] = Decimal(post_q) * mid

    if side == "BUY":
        cash_after = portfolio.cash_vnd - (Decimal(Q) * p_hat * (Decimal(1) + fee_rate))
    else:
        # SELL: cash rises by net proceeds (weight of remaining shares falls)
        cash_after = portfolio.cash_vnd + (
            Decimal(Q) * p_hat * (Decimal(1) - fee_rate)
        )
    wmap = weights(cash_after, positions)
    w_i = 0.0
    for name, wi in wmap.items():
        if name.upper() == sym:
            w_i = float(wi)
            break
    return PostTradeWeightInputs(
        post_qty=post_q,
        weight=w_i,
        weights_map=wmap,
        cash_after=cash_after,
        positions_vnd=positions,
    )


def run_limit_gate(
    *,
    side: Literal["BUY", "SELL"],
    symbol: str,
    Q: int,
    p_ref: Decimal,
    notional: Decimal,
    p_hat: Decimal,
    flags: Sequence[str],
    data_missing: bool,
    band_breach: bool,
    limits: LimitsConfig,
    fees: FeesConfig,
    portfolio: PortfolioView | None,
    adv20_vnd: Decimal | None,
    mid: Decimal,
    opposite_working: bool = False,
    marks: Mapping[str, Decimal] | None = None,
) -> list[LimitCheck]:
    """FORMULAS §C6 — including DATA_QUALITY, SELF_CROSS (§S1c), PORTFOLIO_MISSING."""
    checks: list[LimitCheck] = []
    # SELF_CROSS — FORMULAS §S1c (added to §C6)
    checks.append(
        _check(
            "SELF_CROSS",
            "REJECT" if opposite_working else "PASS",
            opposite_working,
            False,
            "opposite-side WORKING user order" if opposite_working else "no opposite WORKING",
        )
    )
    n_meas = float(notional)
    sev = _wr(n_meas, limits.order_notional_max_vnd)
    checks.append(
        _check(
            "ORDER_NOTIONAL_MAX",
            sev,
            n_meas,
            limits.order_notional_max_vnd.model_dump(),
            "order notional vs max",
        )
    )

    if adv20_vnd and adv20_vnd > 0:
        part = float(Q * p_ref / adv20_vnd)
        sev = _wr(part, limits.participation_adv)
        checks.append(
            _check(
                "PARTICIPATION_ADV",
                sev,
                part,
                limits.participation_adv.model_dump(),
                "Q·P_ref / ADV20_vnd",
            )
        )
    else:
        checks.append(
            _check("PARTICIPATION_ADV", "REJECT", None, None, "DATA_MISSING")
        )

    # LOT
    if Q <= 0 or Q % LOT != 0:
        checks.append(_check("LOT", "REJECT", Q, LOT, "quantity not a positive lot multiple"))
    else:
        checks.append(_check("LOT", "PASS", Q, LOT, "lot ok"))

    # BAND
    if band_breach:
        checks.append(_check("BAND", "WARN", True, False, "BAND_BREACH_LIKELY"))
    else:
        checks.append(_check("BAND", "PASS", False, False, "inside band"))

    # DATA_QUALITY — WARN on integrity/book freshness flags; REJECT on DATA_MISSING
    dq_flags = [
        f
        for f in flags
        if f
        in {
            "INDICATIVE_ONLY",
            "STALE_BOOK_ASOF",
            "VISIBLE_DEPTH_UNRELIABLE",
            "INTEGRITY_UNAVAILABLE",
        }
    ]
    if data_missing or "DATA_MISSING" in flags:
        checks.append(
            _check("DATA_QUALITY", "REJECT", ["DATA_MISSING"], "none allowed", "DATA_MISSING")
        )
    elif dq_flags:
        checks.append(
            _check("DATA_QUALITY", "WARN", dq_flags, "none allowed", "quality flags")
        )
    else:
        checks.append(_check("DATA_QUALITY", "PASS", [], "none allowed", "ok"))

    port_names = (
        "CASH",
        "SELLABLE",
        "RESTRICTED",
        "POST_TRADE_WEIGHT",
        "POST_TRADE_HHI",
        "POST_TRADE_TOP3",
        "LIQUIDITY_DAYS",
    )
    if portfolio is None:
        for name in port_names:
            checks.append(
                _check(name, "REJECT", None, None, "PORTFOLIO_MISSING")
            )
        return checks

    # RESTRICTED — portfolio list only
    if symbol.upper() in {r.upper() for r in portfolio.restricted}:
        checks.append(
            _check("RESTRICTED", "REJECT", symbol, list(portfolio.restricted), "restricted")
        )
    else:
        checks.append(
            _check("RESTRICTED", "PASS", symbol, list(portfolio.restricted), "not restricted")
        )

    fee = fees.buy_fee_rate if side == "BUY" else fees.sell_fee_rate + fees.sell_tax_rate
    if side == "BUY":
        need = Q * p_hat * (Decimal(1) + Decimal(str(fee)))
        avail = portfolio.available_cash
        ok = avail >= need
        checks.append(
            _check(
                "CASH",
                "PASS" if ok else "REJECT",
                float(avail),
                float(need),
                "available_cash vs Q·P̂·(1+fee)",
            )
        )
        checks.append(_check("SELLABLE", "PASS", None, None, "N/A for BUY"))
    else:
        sellable = portfolio.sellable(symbol)
        ok = sellable >= Q
        checks.append(
            _check(
                "SELLABLE",
                "PASS" if ok else "REJECT",
                sellable,
                Q,
                "sellable = settled − reserved",
            )
        )
        checks.append(_check("CASH", "PASS", float(portfolio.cash_vnd), None, "N/A for SELL"))

    # post-trade weights — FORMULAS §C6 (per-name marks; existing + working BUY + Q)
    fee_dec = Decimal(str(fee))
    pt = post_trade_weight_inputs(
        portfolio=portfolio,
        symbol=symbol,
        side=side,
        Q=Q,
        mid=mid,
        marks=marks,
        p_hat=p_hat,
        fee_rate=fee_dec,
    )
    post_q = pt.post_qty
    w = pt.weights_map
    w_i = pt.weight
    sev = _wr(w_i, limits.post_trade_weight)
    checks.append(
        _check(
            "POST_TRADE_WEIGHT",
            sev,
            w_i,
            limits.post_trade_weight.model_dump(),
            "post-trade weight (existing+working+new)",
        )
    )
    hhi_v = hhi(w)
    sev = _wr(hhi_v, limits.post_trade_hhi)
    checks.append(
        _check("POST_TRADE_HHI", sev, hhi_v, limits.post_trade_hhi.model_dump(), "HHI")
    )
    t3 = top_k(w, 3)
    sev = _wr(t3, limits.post_trade_top3)
    checks.append(
        _check("POST_TRADE_TOP3", sev, t3, limits.post_trade_top3.model_dump(), "top3")
    )

    rho = limits.participation_rate
    if adv20_vnd and adv20_vnd > 0:
        ld = liquidity_days(qty=post_q, price=mid, rho=rho, adv20_vnd=adv20_vnd)
        if ld is None:
            checks.append(_check("LIQUIDITY_DAYS", "REJECT", None, None, "DATA_MISSING"))
        else:
            sev = _wr(ld, limits.liquidity_days)
            checks.append(
                _check(
                    "LIQUIDITY_DAYS",
                    sev,
                    ld,
                    limits.liquidity_days.model_dump(),
                    "post-trade LD",
                )
            )
    else:
        checks.append(_check("LIQUIDITY_DAYS", "REJECT", None, None, "DATA_MISSING"))

    return checks


def _phase_cont(phase: str) -> bool:
    p = phase.upper()
    return p.startswith("CONT")


def _indicative(book: BookSnapshot) -> bool:
    p = book.phase.upper()
    if p in {"ATO", "ATC"} or p.startswith("ATO") or p.startswith("ATC"):
        return True
    return not book.bids and not book.asks


def pretrade(
    *,
    symbol: str,
    side: Literal["BUY", "SELL"],
    notional_vnd: Decimal | None = None,
    quantity: int | None = None,
    limit_px: Decimal | None = None,
    rho: float | None = None,
    as_of: datetime | None = None,
    book: BookSnapshot | None = None,
    adv20_vnd: Decimal | None = None,
    sigma_d: float | None = None,
    ev: EvProfile | None = None,
    start_slot: int = 0,
    integrity: IntegrityContext | None = None,
    feed_health: FeedHealth | None = None,
    portfolio: PortfolioView | None = None,
    limits: LimitsConfig,
    fees: FeesConfig,
    portfolio_id: str = "none",
    universe: Sequence[str] | None = None,
    is_future: bool | None = None,
    opposite_working: bool = False,
    marks: Mapping[str, Decimal] | None = None,
) -> PretradeResult:
    """Pure pretrade of (inputs, state ≤ as_of, configs). FORMULAS §C."""
    validate_request(
        symbol=symbol,
        side=side,
        notional_vnd=notional_vnd,
        quantity=quantity,
        universe=universe,
        is_future=is_future,
    )
    sym = symbol.strip().upper()
    side_u: Literal["BUY", "SELL"] = "BUY" if side.upper() == "BUY" else "SELL"
    rho_v = limits.participation_rate if rho is None else float(rho)
    kappa = (float(limits.impact_kappa[0]), float(limits.impact_kappa[1]))
    ch = config_hash(limits, fees, portfolio_id)
    flags: list[str] = []
    integ = integrity or IntegrityContext()
    health = feed_health

    if book is None:
        flags.append("DATA_MISSING")
        data_missing = True
        p_ref = Decimal(1)
        mid = Decimal(1)
        levels: list[BookLevel] = []
        ceil_px = floor_px = None
        spread_bps = 0.0
        as_of_dt = as_of or datetime(1970, 1, 1, tzinfo=UTC)
        phase_for_stale = "CONT_AM"
    else:
        as_of_dt = as_of or book.exchange_ts
        # Fill book_age_s from snapshot if caller did not supply FeedHealth age
        if health is None:
            fresh_ts = book.last_recv_ts or book.recv_ts
            age = (as_of_dt - fresh_ts).total_seconds()
            health = FeedHealth(book_age_s=age)
        elif health.book_age_s is None:
            fresh_ts = book.last_recv_ts or book.recv_ts
            health = FeedHealth(
                in_disconnect=health.in_disconnect,
                feed_silent=health.feed_silent,
                book_age_s=(as_of_dt - fresh_ts).total_seconds(),
                p99_gap_s=health.p99_gap_s,
            )
        phase_for_stale = book.phase
        if is_stale_book_asof(phase=phase_for_stale, health=health):
            flags.append("STALE_BOOK_ASOF")
        if _indicative(book):
            flags.append("INDICATIVE_ONLY")
        levels = list(book.asks if side_u == "BUY" else book.bids)
        if not levels or levels[0].qty <= 0:
            flags.append("INDICATIVE_ONLY")
        p_ref = levels[0].px if levels else Decimal(1)
        b1 = book.bids[0].px if book.bids else p_ref
        a1 = book.asks[0].px if book.asks else p_ref
        mid = (b1 + a1) / 2 if book.bids and book.asks else p_ref
        spread_bps = float((a1 - b1) / mid * 10000) if mid > 0 and book.bids and book.asks else 0.0
        ceil_px, floor_px = book.ceil_px, book.floor_px
        data_missing = False

    if book is None and health is not None and is_stale_book_asof(
        phase=phase_for_stale, health=health
    ):
        flags.append("STALE_BOOK_ASOF")

    if not integ.available:
        flags.append("INTEGRITY_UNAVAILABLE")
    if integ.visible_depth_unreliable:
        flags.append("VISIBLE_DEPTH_UNRELIABLE")

    Q = lot_round_quantity(
        side=side_u,
        notional_vnd=notional_vnd,
        quantity=quantity,
        p_ref=p_ref,
    )
    walk = walk_book(
        side=side_u,
        Q=Q,
        levels=levels,
        mid=mid,
        limit_px=limit_px,
        ceil_px=ceil_px,
        floor_px=floor_px,
    )

    hist_missing = adv20_vnd is None or sigma_d is None or (
        adv20_vnd is not None and adv20_vnd <= 0
    )
    if hist_missing:
        flags.append("DATA_MISSING")
        data_missing = True
        adv_shares = 0.0
        sig = 0.0
    else:
        assert adv20_vnd is not None and sigma_d is not None
        adv_shares = float(adv20_vnd / p_ref) if p_ref > 0 else 0.0
        sig = float(sigma_d)

    if ev is None:
        ev = build_ev_profile(
            prior_session_slot_vols={},
            n_prior_sessions=0,
            adv20_shares=adv_shares,
        )
    if ev.flat_profile and "FLAT_PROFILE" not in flags:
        # schedule will also add; keep once
        pass

    imp = sqrt_impact(
        Q=Q,
        mid=mid,
        spread_bps=spread_bps,
        sigma_d=sig,
        adv20_shares=adv_shares,
        kappa=kappa,
        side=side_u,
        ceil_px=ceil_px,
        floor_px=floor_px,
        fillable_inside_band=walk.fillable_inside_band,
    )
    if imp.band_breach_likely:
        flags.append("BAND_BREACH_LIKELY")

    sched = schedule(
        Q=Q,
        rho=rho_v,
        ev=ev,
        start_slot=start_slot,
        adv20_shares=adv_shares,
    )
    for f in sched.flags:
        if f not in flags:
            flags.append(f)

    notional_used = (
        notional_vnd if notional_vnd is not None else (Decimal(Q) * p_ref)
    )
    checks = run_limit_gate(
        side=side_u,
        symbol=sym,
        Q=Q,
        p_ref=p_ref,
        notional=notional_used,
        p_hat=imp.p_hat,
        flags=flags,
        data_missing=data_missing,
        band_breach=imp.band_breach_likely,
        limits=limits,
        fees=fees,
        portfolio=portfolio,
        adv20_vnd=adv20_vnd,
        mid=mid,
        opposite_working=opposite_working,
        marks=marks,
    )
    overall = _worst(checks)

    # display as_of in +07
    if as_of_dt.tzinfo is None:
        as_of_dt = as_of_dt.replace(tzinfo=UTC)
    data_as_of = as_of_dt.astimezone().isoformat()

    inputs_echo = {
        "symbol": sym,
        "side": side_u,
        "notional_vnd": str(notional_vnd) if notional_vnd is not None else None,
        "quantity": quantity,
        "limit_px": str(limit_px) if limit_px is not None else None,
        "rho": rho_v,
        "as_of": data_as_of,
        "config_hash": ch,
        "portfolio": portfolio_id,
        "mid": str(mid),
    }
    integrity_out = {
        "available": integ.available,
        "visible_depth_unreliable": integ.visible_depth_unreliable,
        "wall_qty_t0": integ.wall_qty_t0,
        "wall_vnd_t0": _vnd_int_str(integ.wall_vnd_t0),
        "net_cancelled_qty": integ.net_cancelled_qty,
        "net_cancelled_vnd": _vnd_int_str(integ.net_cancelled_vnd),
        "pulled_qty": integ.pulled_qty,
        "pulled_vnd": _vnd_int_str(integ.pulled_vnd),
        "thin_book": integ.thin_book,
        "active_liquidity_trap": integ.active_liquidity_trap,
        "median_tau_lb": integ.median_tau_lb,
        # Informational (not a flag): book age + session p99 inter-frame gap
        "book_age_s": (
            round(health.book_age_s, 2) if health and health.book_age_s is not None else None
        ),
        "p99_gap_s": (
            round(health.p99_gap_s, 2) if health and health.p99_gap_s is not None else None
        ),
        "feed_silent": bool(health.feed_silent) if health else None,
        "in_disconnect": bool(health.in_disconnect) if health else None,
    }
    body = {
        "Q": Q,
        "Q_vis": walk.Q_vis,
        "pct_vis": walk.pct_vis,
        "VWAP_vis": str(walk.VWAP_vis) if walk.VWAP_vis is not None else None,
        "cost_vis_bps": walk.cost_vis_bps,
        "impact_bps": list(imp.impact_bps),
        "cost_vnd": [_vnd_int_str(imp.cost_vnd[0]), _vnd_int_str(imp.cost_vnd[1])],
        "minutes": sched.minutes,
        "days": sched.days,
        "flags": flags,
        "checks": [asdict(c) for c in checks],
        "overall": overall,
        "inputs_echo": inputs_echo,
        "data_as_of": data_as_of,
        "source": "NEO",
        "history_source": "SSI",
        "integrity": integrity_out,
        "config_hash": ch,
    }
    rh = result_hash_of(body)
    return PretradeResult(
        Q=Q,
        Q_vis=walk.Q_vis,
        pct_vis=walk.pct_vis,
        VWAP_vis=walk.VWAP_vis,
        cost_vis_bps=walk.cost_vis_bps,
        impact_bps=imp.impact_bps,
        cost_vnd=imp.cost_vnd,
        minutes=sched.minutes,
        days=sched.days,
        flags=flags,
        checks=checks,
        overall=overall,
        inputs_echo=inputs_echo,
        data_as_of=data_as_of,
        source="NEO",
        history_source="SSI",
        integrity=integrity_out,
        result_hash=rh,
        config_hash=ch,
        walk_levels=tuple(walk.levels_used),
    )


def record(
    result: PretradeResult,
    *,
    conn: Connection,
    run_context: Mapping[str, Any] | None = None,
    actor: str = "SYSTEM",
) -> None:
    """Persist one ops.audit_log row. F008 MUST call this same function."""
    from undercurrent.store import repositories as repos

    after = {
        "inputs_echo": result.inputs_echo,
        "result_hash": result.result_hash,
        "config_hash": result.config_hash,
        "data_as_of": result.data_as_of,
        "overall": result.overall,
        "flags": result.flags,
        "run_context": dict(run_context or {}),
        "Q": result.Q,
        "Q_vis": result.Q_vis,
        "pct_vis": result.pct_vis,
        "VWAP_vis": str(result.VWAP_vis) if result.VWAP_vis is not None else None,
        "cost_vis_bps": result.cost_vis_bps,
        "impact_bps": list(result.impact_bps),
        "cost_vnd": [str(result.cost_vnd[0]), str(result.cost_vnd[1])],
        "minutes": result.minutes,
        "days": result.days,
        "integrity": result.integrity,
        "mid": result.inputs_echo.get("mid"),
        "checks": [c.__dict__ if hasattr(c, "__dict__") else c for c in result.checks],
    }
    repos.insert_pretrade_audit(
        conn,
        actor=actor,
        entity_id=result.result_hash[:32],
        after_state=after,
    )


def default_paths() -> tuple[Path, Path, Path]:
    root = Path(__file__).resolve().parents[3]
    init = root / "configs" / "portfolio_init.yaml"
    demo = root / "configs" / "portfolio_demo.yaml"
    port = init if init.exists() else demo
    return (
        root / "configs" / "limits.yaml",
        root / "configs" / "fees.yaml",
        port,
    )
