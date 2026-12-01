"""POST /v1/pretrade — F006 compute + audit (no audit in public mode); GET context."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.api.json_fmt import normalize_tree
from undercurrent.api.params import AsOf, PositiveDecimal, Quantity, Rho, Side, Text
from undercurrent.bars.baseline import adv20_vnd, sigma_d
from undercurrent.execution.book_freshness import load_session_feed_from_db
from undercurrent.execution.cli import HCM, _book_from_db, _parse_as_of
from undercurrent.execution.format_out import result_to_json
from undercurrent.execution.impact import build_ev_profile
from undercurrent.execution.integrity import active_engine_config_hash, load_integrity_context
from undercurrent.execution.pretrade import (
    IntegrityContext,
    PretradeError,
    default_paths,
    load_fees,
    load_limits,
    pretrade,
    record,
)
from undercurrent.risk.marks import load_holding_marks
from undercurrent.risk.portfolio_ledger import resolve_portfolio_as_of
from undercurrent.store import queries as q

router = APIRouter(tags=["pretrade"])


@router.get("/pretrade/context")
def pretrade_context(
    conn: Annotated[Connection, Depends(db_conn)],
    symbol: Annotated[str, Query(min_length=1)],
    as_of: Annotated[AsOf, Query()],
    portfolio: Annotated[str, Query()] = "sim_default",
) -> dict[str, Any]:
    """Idle ticket context: L3 book, ADV20, σ_d, portfolio position at as_of."""
    as_of_ts = _parse_as_of(as_of)
    if as_of_ts is None:
        raise HTTPException(status_code=422, detail="as_of required")
    sym = symbol.upper()
    session_d = as_of_ts.astimezone(HCM).date()
    feed_snap = load_session_feed_from_db(conn, session_d.isoformat(), as_of_ts, [sym])
    last_r = feed_snap.last_recv_by_symbol.get(sym) if feed_snap else None
    book = _book_from_db(conn, sym, as_of_ts, last_recv_ts=last_r)
    levels: dict[str, list[dict[str, Any]]] = {"bid": [], "ask": []}
    if book:
        for i, lv in enumerate(book.bids[:3], start=1):
            levels["bid"].append({"level": i, "px": str(lv.px), "qty": int(lv.qty)})
        for i, lv in enumerate(book.asks[:3], start=1):
            levels["ask"].append({"level": i, "px": str(lv.px), "qty": int(lv.qty)})
    adv_f = adv20_vnd(conn, symbol=sym, asof=session_d)
    sig = sigma_d(conn, symbol=sym, asof=session_d)
    snap = q.portfolio_snapshot(conn, code=portfolio, on_date=session_d) or {}
    holdings = snap.get("holdings") or snap.get("positions") or []
    pos = next((h for h in holdings if str(h.get("symbol") or "").upper() == sym), None)
    payload = {
        "symbol": sym,
        "as_of": as_of,
        "portfolio": portfolio,
        "book": levels,
        # The snapshot's own price band (NEO); null when it carries none.
        "ceil_px": str(book.ceil_px) if book and book.ceil_px is not None else None,
        "floor_px": str(book.floor_px) if book and book.floor_px is not None else None,
        "adv20_vnd": str(adv_f) if adv_f is not None else None,
        "sigma_d": float(sig) if sig is not None else None,
        "position": pos,
        "cash_vnd": snap.get("cash_vnd"),
    }
    return wrap(
        normalize_tree(payload),
        data_as_of=as_of_ts,
        mode="REPLAY",
        source="NEO",
        quality="OK" if book else "NO_DATA",
    )


class PretradeBody(BaseModel):
    symbol: Text
    side: Literal["BUY", "SELL", "buy", "sell"]
    as_of: AsOf
    notional: PositiveDecimal | None = None
    qty: Quantity | None = Field(default=None, alias="quantity")
    portfolio: Text | None = None
    limit: PositiveDecimal | None = None
    rho: Rho | None = None

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def _xor(self) -> PretradeBody:
        if (self.notional is None) == (self.qty is None):
            raise ValueError("Provide exactly one of notional or qty")
        return self


@router.post("/pretrade")
def post_pretrade(
    body: PretradeBody,
    request: Request,
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    limits_p, fees_p, port_p = default_paths()
    limits = load_limits(limits_p)
    fees = load_fees(fees_p)
    side_u: Literal["BUY", "SELL"] = "BUY" if body.side.upper() == "BUY" else "SELL"
    as_of = _parse_as_of(body.as_of)
    if as_of is None:
        raise HTTPException(status_code=422, detail="as_of required")
    session_d = as_of.astimezone(HCM).date()
    eng_hash = active_engine_config_hash()
    code = body.portfolio or "sim_default"
    port, _pid = resolve_portfolio_as_of(
        conn,
        portfolio_code=code,
        as_of=as_of,
        config_hash=eng_hash,
        init_path=port_p,
    )
    notional = Decimal(body.notional) if body.notional else None
    qty = body.qty
    limit_px = Decimal(body.limit) if body.limit else None
    try:
        sym = body.symbol.upper()
        # Same history path as CLI: ADV20 / σ_d from ref.daily_bar baselines
        adv_f = adv20_vnd(conn, symbol=sym, asof=session_d)
        sig = sigma_d(conn, symbol=sym, asof=session_d)
        adv = Decimal(str(adv_f)) if adv_f is not None else None
        feed_snap = load_session_feed_from_db(
            conn, session_d.isoformat(), as_of, [sym]
        )
        last_r = feed_snap.last_recv_by_symbol.get(sym) if feed_snap else None
        book = _book_from_db(conn, sym, as_of, last_recv_ts=last_r)
        integ = load_integrity_context(
            conn,
            symbol=sym,
            side=side_u,
            as_of=as_of,
            session_date=session_d,
            config_hash=eng_hash,
        )
        fh = feed_snap.health_for(sym) if feed_snap is not None else None
        adv_shares = 0.0
        if adv and book:
            if side_u == "BUY" and book.asks and book.asks[0].px > 0:
                adv_shares = float(adv / book.asks[0].px)
            elif side_u == "SELL" and book.bids and book.bids[0].px > 0:
                adv_shares = float(adv / book.bids[0].px)
        ev = build_ev_profile(
            prior_session_slot_vols={},
            n_prior_sessions=0,
            adv20_shares=adv_shares,
        )
        hold_syms = [h.symbol for h in (port.holdings if port else ())]
        marks = load_holding_marks(
            conn, symbols=[*hold_syms, sym], as_of=as_of, session_date=session_d
        )
        result = pretrade(
            symbol=body.symbol,
            side=side_u,
            notional_vnd=notional,
            quantity=qty,
            limit_px=limit_px,
            rho=body.rho,
            as_of=as_of,
            book=book,
            adv20_vnd=adv,
            sigma_d=sig,
            ev=ev,
            integrity=integ or IntegrityContext(available=False),
            feed_health=fh,
            portfolio=port,
            limits=limits,
            fees=fees,
            portfolio_id=code,
            universe=[sym],
            marks=marks,
        )
    except PretradeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # The public site only computes: no audit row (its database role cannot write).
    if request.app.state.public is None:
        from undercurrent.api.deps import get_engine

        eng = get_engine()
        with eng.begin() as wconn:
            record(result, conn=wconn, actor="API", run_context={"source": "api"})

    from undercurrent.api.quick_read import pretrade_quick_read

    payload = result_to_json(result)
    payload["result_hash"] = result.result_hash
    payload["quick_read"] = pretrade_quick_read(payload)
    return wrap(
        payload,
        data_as_of=result.data_as_of,
        mode="REPLAY",
        source="NEO",
        quality="OK",
        pretrade_config_hash=result.config_hash,
        engine_config_hash=eng_hash,
    )


def _log_notionals_vnd(lo_bn: float = 1.0, hi_bn: float = 50.0, n: int = 12) -> list[Decimal]:
    """Log-spaced notionals from lo_bn..hi_bn (billion VND)."""
    import math

    if n < 2:
        return [Decimal(str(int(lo_bn * 1e9)))]
    out: list[Decimal] = []
    for i in range(n):
        t = i / (n - 1)
        bn = lo_bn * math.exp(math.log(hi_bn / lo_bn) * t)
        out.append(Decimal(str(int(round(bn * 1e9)))))
    # dedupe while preserving order
    seen: set[str] = set()
    uniq: list[Decimal] = []
    for v in out:
        k = str(v)
        if k in seen:
            continue
        seen.add(k)
        uniq.append(v)
    return uniq


def _rho_participation_grid() -> list[float]:
    """Participation rate ρ grid (cost-curve schedule only)."""
    return [0.05, 0.10, 0.15, 0.20, 0.25, 0.30]


def _tod_slot_labels() -> list[str]:
    """CONT time-of-day slots for cost surface Y axis (FORMULAS §C3 UI)."""
    return ["09:15", "10:00", "11:00", "13:00", "14:00", "14:30"]


@router.get("/pretrade/cost-curve")
def pretrade_cost_curve(
    conn: Annotated[Connection, Depends(db_conn)],
    symbol: Annotated[str, Query(min_length=1)],
    as_of: Annotated[AsOf, Query()],
    side: Annotated[Side, Query()] = "BUY",
    rho: Annotated[Rho, Query()] = 0.10,
    portfolio: Annotated[str, Query()] = "sim_default",
) -> dict[str, Any]:
    """FORMULAS §C3–§C5 impact band + est. minutes for log notionals 1..50 bn at as_of."""
    from undercurrent.execution.impact import lot_round_quantity, schedule, sqrt_impact

    as_of_ts = _parse_as_of(as_of)
    if as_of_ts is None:
        raise HTTPException(status_code=422, detail="as_of required")
    sym = symbol.upper()
    side_u: Literal["BUY", "SELL"] = "BUY" if side.upper() == "BUY" else "SELL"
    session_d = as_of_ts.astimezone(HCM).date()
    limits_p, _, _ = default_paths()
    limits = load_limits(limits_p)
    warn_n = Decimal(str(float(limits.order_notional_max_vnd.warn)))
    reject_n = Decimal(str(float(limits.order_notional_max_vnd.reject)))
    kappa = (float(limits.impact_kappa[0]), float(limits.impact_kappa[1]))

    adv_f = adv20_vnd(conn, symbol=sym, asof=session_d)
    sig = sigma_d(conn, symbol=sym, asof=session_d)
    feed_snap = load_session_feed_from_db(conn, session_d.isoformat(), as_of_ts, [sym])
    last_r = feed_snap.last_recv_by_symbol.get(sym) if feed_snap else None
    book = _book_from_db(conn, sym, as_of_ts, last_recv_ts=last_r)
    if book is None or not book.asks or not book.bids:
        return wrap(
            {
                "symbol": sym,
                "side": side_u,
                "as_of": as_of,
                "points": [],
                "warn_notional_vnd": str(warn_n),
                "reject_notional_vnd": str(reject_n),
            },
            data_as_of=as_of_ts,
            mode="REPLAY",
            source="NEO",
            quality="NO_DATA",
        )
    mid = (book.asks[0].px + book.bids[0].px) / Decimal(2)
    spread_bps = (
        float((book.asks[0].px - book.bids[0].px) / mid * Decimal(10000)) if mid > 0 else 0.0
    )
    p_ref = book.asks[0].px if side_u == "BUY" else book.bids[0].px
    adv = Decimal(str(adv_f)) if adv_f is not None else Decimal(0)
    adv_shares = float(adv / p_ref) if p_ref > 0 and adv > 0 else 0.0
    sigma = float(sig) if sig is not None else 0.0
    ev = build_ev_profile(
        prior_session_slot_vols={},
        n_prior_sessions=0,
        adv20_shares=adv_shares,
    )
    # CONT slot index from clock (flat EV → start 0 is fine for minutes estimate)
    start_slot = 0
    points: list[dict[str, Any]] = []
    for notional in _log_notionals_vnd():
        Q = lot_round_quantity(
            side=side_u,
            notional_vnd=notional,
            quantity=None,
            p_ref=p_ref,
        )
        if Q <= 0:
            continue
        imp = sqrt_impact(
            Q=Q,
            mid=mid,
            spread_bps=spread_bps,
            sigma_d=sigma,
            adv20_shares=adv_shares,
            kappa=kappa,
            side=side_u,
        )
        sched = schedule(
            Q=Q,
            rho=rho,
            ev=ev,
            start_slot=start_slot,
            adv20_shares=adv_shares,
        )
        points.append(
            {
                "notional_vnd": str(notional),
                "Q": Q,
                "impact_bps_lo": imp.impact_bps[0],
                "impact_bps_hi": imp.impact_bps[1],
                "minutes": sched.minutes,
                "days": sched.days,
            }
        )
    _ = portfolio  # reserved for gate overlays later
    return wrap(
        {
            "symbol": sym,
            "side": side_u,
            "as_of": as_of,
            "mid": str(mid),
            "points": points,
            "warn_notional_vnd": str(warn_n),
            "reject_notional_vnd": str(reject_n),
        },
        data_as_of=as_of_ts,
        mode="REPLAY",
        source="NEO",
        quality="OK",
    )


@router.get("/pretrade/cost-surface")
def pretrade_cost_surface(
    conn: Annotated[Connection, Depends(db_conn)],
    symbol: Annotated[str, Query(min_length=1)],
    as_of: Annotated[AsOf, Query()],
    side: Annotated[Side, Query()] = "BUY",
    portfolio: Annotated[str, Query()] = "sim_default",
) -> dict[str, Any]:
    """FORMULAS §C3 UI — impact vs notional × time-of-day (ρ-independent impact).

    Impact I_bps does not depend on ρ; Y axis is CONT clock slots. Cells also
    carry schedule minutes at ρ=0.10 starting from that slot for tooltips.
    """
    from undercurrent.execution.impact import lot_round_quantity, schedule, sqrt_impact

    as_of_ts = _parse_as_of(as_of)
    if as_of_ts is None:
        raise HTTPException(status_code=422, detail="as_of required")
    sym = symbol.upper()
    side_u: Literal["BUY", "SELL"] = "BUY" if side.upper() == "BUY" else "SELL"
    session_d = as_of_ts.astimezone(HCM).date()
    limits_p, _, _ = default_paths()
    limits = load_limits(limits_p)
    warn_n = Decimal(str(float(limits.order_notional_max_vnd.warn)))
    reject_n = Decimal(str(float(limits.order_notional_max_vnd.reject)))
    kappa = (float(limits.impact_kappa[0]), float(limits.impact_kappa[1]))
    notionals = _log_notionals_vnd()
    tod = _tod_slot_labels()
    rho_fixed = 0.10

    adv_f = adv20_vnd(conn, symbol=sym, asof=session_d)
    sig = sigma_d(conn, symbol=sym, asof=session_d)
    feed_snap = load_session_feed_from_db(conn, session_d.isoformat(), as_of_ts, [sym])
    last_r = feed_snap.last_recv_by_symbol.get(sym) if feed_snap else None
    book = _book_from_db(conn, sym, as_of_ts, last_recv_ts=last_r)
    empty: dict[str, Any] = {
        "symbol": sym,
        "side": side_u,
        "as_of": as_of,
        "mid": None,
        "axes": {
            "notional_vnd": [str(n) for n in notionals],
            "tod": tod,
            "rho": [rho_fixed],  # compat: surface no longer varies in ρ
        },
        "cells": [],
        "warn_notional_vnd": str(warn_n),
        "reject_notional_vnd": str(reject_n),
        "note": "impact_bps is ρ-independent (FORMULAS §C3); Y = time-of-day",
    }
    if book is None or not book.asks or not book.bids:
        return wrap(
            empty,
            data_as_of=as_of_ts,
            mode="REPLAY",
            source="NEO",
            quality="NO_DATA",
        )
    mid = (book.asks[0].px + book.bids[0].px) / Decimal(2)
    spread_bps = (
        float((book.asks[0].px - book.bids[0].px) / mid * Decimal(10000)) if mid > 0 else 0.0
    )
    p_ref = book.asks[0].px if side_u == "BUY" else book.bids[0].px
    adv = Decimal(str(adv_f)) if adv_f is not None else Decimal(0)
    adv_shares = float(adv / p_ref) if p_ref > 0 and adv > 0 else 0.0
    sigma = float(sig) if sig is not None else 0.0
    ev = build_ev_profile(
        prior_session_slot_vols={},
        n_prior_sessions=0,
        adv20_shares=adv_shares,
    )
    # Map ToD labels onto CONT slot indices (~225 one-minute slots).
    cells: list[dict[str, Any]] = []
    n_slots = max(ev.by_slot.keys(), default=224) + 1
    for yi, label in enumerate(tod):
        start_slot = min(yi * max(1, n_slots // max(len(tod), 1)), max(0, n_slots - 1))
        for notional in notionals:
            Q = lot_round_quantity(
                side=side_u,
                notional_vnd=notional,
                quantity=None,
                p_ref=p_ref,
            )
            if Q <= 0:
                continue
            imp = sqrt_impact(
                Q=Q,
                mid=mid,
                spread_bps=spread_bps,
                sigma_d=sigma,
                adv20_shares=adv_shares,
                kappa=kappa,
                side=side_u,
            )
            sched = schedule(
                Q=Q,
                rho=rho_fixed,
                ev=ev,
                start_slot=start_slot,
                adv20_shares=adv_shares,
            )
            cells.append(
                {
                    "notional_vnd": str(notional),
                    "tod": label,
                    "rho": rho_fixed,
                    "Q": Q,
                    "impact_bps_lo": imp.impact_bps[0],
                    "impact_bps_hi": imp.impact_bps[1],
                    "minutes": sched.minutes,
                    "days": sched.days,
                }
            )
    _ = portfolio
    return wrap(
        {
            **empty,
            "mid": str(mid),
            "cells": cells,
        },
        data_as_of=as_of_ts,
        mode="REPLAY",
        source="NEO",
        quality="OK",
    )
