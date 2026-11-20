"""POST /v1/pretrade — F006 compute + audit only; GET context for idle ticket."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.api.json_fmt import normalize_tree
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
from undercurrent.risk.portfolio import YamlDemoPortfolioProvider
from undercurrent.store import queries as q

router = APIRouter(tags=["pretrade"])


@router.get("/pretrade/context")
def pretrade_context(
    conn: Annotated[Connection, Depends(db_conn)],
    symbol: Annotated[str, Query(min_length=1)],
    as_of: Annotated[str, Query()],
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
    symbol: str
    side: Literal["BUY", "SELL", "buy", "sell"]
    as_of: str
    notional: str | None = None
    qty: int | None = Field(default=None, alias="quantity")
    portfolio: str | None = None
    limit: str | None = None
    rho: float | None = None

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def _xor(self) -> PretradeBody:
        if (self.notional is None) == (self.qty is None):
            raise ValueError("Provide exactly one of notional or qty")
        return self


@router.post("/pretrade")
def post_pretrade(
    body: PretradeBody,
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    limits_p, fees_p, port_p = default_paths()
    limits = load_limits(limits_p)
    fees = load_fees(fees_p)
    port = YamlDemoPortfolioProvider(port_p).get()
    side_u: Literal["BUY", "SELL"] = "BUY" if body.side.upper() == "BUY" else "SELL"
    as_of = _parse_as_of(body.as_of)
    if as_of is None:
        raise HTTPException(status_code=422, detail="as_of required")
    session_d = as_of.astimezone(HCM).date()
    eng_hash = active_engine_config_hash()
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
            portfolio_id=body.portfolio or "sim_default",
            universe=[sym],
        )
    except PretradeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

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
