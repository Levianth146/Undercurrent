"""Simulated orders POST/GET — hash gate only (no F006 recompute on submit)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn, load_pretrade_snapshot, verify_pretrade_inputs
from undercurrent.api.envelope import wrap
from undercurrent.execution.cli import HCM, _parse_as_of, _submit_sim_order
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.execution.pretrade import (
    LimitCheck,
    PretradeResult,
    default_paths,
    load_fees,
    load_limits,
)
from undercurrent.store import queries as q
from undercurrent.store.db import make_engine

router = APIRouter(tags=["sim-orders"])


class SimOrderBody(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL", "buy", "sell"]
    as_of: str
    pretrade_result_hash: str
    notional: str | None = None
    qty: int | None = Field(default=None, alias="quantity")
    portfolio: str | None = None
    limit: str | None = None
    rho: float | None = None

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def _xor(self) -> SimOrderBody:
        if (self.notional is None) == (self.qty is None):
            raise ValueError("Provide exactly one of notional or qty")
        return self


def _result_from_audit(snap: dict[str, Any]) -> PretradeResult:
    """Rebuild PretradeResult from PRETRADE audit snapshot (no recompute)."""
    checks_raw = snap.get("checks") or []
    checks: list[LimitCheck] = []
    for c in checks_raw:
        if isinstance(c, dict):
            checks.append(
                LimitCheck(
                    name=str(c.get("name", "")),
                    severity=cast(Any, str(c.get("severity", "PASS"))),
                    measured=c.get("measured"),
                    threshold=c.get("threshold"),
                    reason=str(c.get("reason", "")),
                )
            )
    impact = snap.get("impact_bps") or [0.0, 0.0]
    cost = snap.get("cost_vnd") or [0, 0]
    return PretradeResult(
        Q=int(snap.get("Q") or 0),
        Q_vis=int(snap.get("Q_vis") or 0),
        pct_vis=float(snap.get("pct_vis") or 0.0),
        VWAP_vis=Decimal(str(snap["VWAP_vis"])) if snap.get("VWAP_vis") is not None else None,
        cost_vis_bps=float(snap["cost_vis_bps"]) if snap.get("cost_vis_bps") is not None else None,
        impact_bps=(float(impact[0]), float(impact[1])),
        cost_vnd=(Decimal(str(cost[0])), Decimal(str(cost[1]))),
        minutes=int(snap["minutes"]) if snap.get("minutes") is not None else None,
        days=float(snap["days"]) if snap.get("days") is not None else None,
        flags=list(snap.get("flags") or []),
        checks=checks,
        overall=cast(Any, str(snap.get("overall") or "REJECT")),
        inputs_echo=dict(snap.get("inputs_echo") or {}),
        data_as_of=str(snap.get("data_as_of") or ""),
        source="NEO",
        history_source="SSI",
        integrity=dict(snap.get("integrity") or {}),
        result_hash=str(snap.get("result_hash") or ""),
        config_hash=str(snap.get("config_hash") or ""),
    )


@router.post("/sim/orders")
def post_sim_order(
    body: SimOrderBody,
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    snap = load_pretrade_snapshot(conn, result_hash=body.pretrade_result_hash)
    if snap is None:
        raise HTTPException(status_code=422, detail="Unknown or expired pretrade_result_hash")
    verify_pretrade_inputs(
        snap,
        symbol=body.symbol,
        side=body.side,
        as_of=body.as_of,
        portfolio=body.portfolio,
        notional=body.notional,
        qty=body.qty,
    )
    result = _result_from_audit(snap)
    limits_p, fees_p, _port_p = default_paths()
    limits = load_limits(limits_p)
    fees = load_fees(fees_p)
    as_of = _parse_as_of(body.as_of)
    if as_of is None:
        raise HTTPException(status_code=422, detail="as_of required")
    session_d = as_of.astimezone(HCM).date()
    eng_hash = active_engine_config_hash()
    side_u: Literal["BUY", "SELL"] = "BUY" if body.side.upper() == "BUY" else "SELL"

    code = body.portfolio or "demo"
    prow = conn.execute(
        text("SELECT portfolio_id FROM risk.portfolio WHERE code = :c"),
        {"c": code},
    ).mappings().first()
    eng = make_engine()
    if not prow:
        with eng.begin() as wconn:
            wconn.execute(
                text(
                    "INSERT INTO risk.portfolio (code, name, cash_vnd) "
                    "VALUES (:c, :n, 0) ON CONFLICT (code) DO NOTHING"
                ),
                {"c": code, "n": "API demo"},
            )
            prow = wconn.execute(
                text("SELECT portfolio_id FROM risk.portfolio WHERE code = :c"),
                {"c": code},
            ).mappings().first()
    if not prow:
        raise HTTPException(status_code=422, detail="portfolio not found")
    pid = int(prow["portfolio_id"])
    run_id = f"API-SUBMIT-{session_d.isoformat()}"
    mid = Decimal("1")
    echo = snap.get("inputs_echo") or {}
    if echo.get("mid"):
        mid = Decimal(str(echo["mid"]))

    with eng.begin() as wconn:
        oid = _submit_sim_order(
            wconn,
            result=result,
            symbol=body.symbol.upper(),
            side=side_u,
            limit_px=Decimal(body.limit) if body.limit else None,
            rho=float(body.rho if body.rho is not None else limits.participation_rate),
            as_of=as_of,
            fees=fees,
            portfolio_id=pid,
            sim_port=None,
            mid=mid,
            run_id=run_id,
        )
        order = q.get_sim_order(wconn, order_id=oid)

    return wrap(
        order,
        data_as_of=as_of,
        mode="REPLAY",
        source="NEO",
        quality="OK",
        run_id=run_id,
        engine_config_hash=eng_hash,
        pretrade_config_hash=str(snap.get("config_hash") or result.config_hash),
    )


@router.get("/sim/orders")
def list_orders(
    conn: Annotated[Connection, Depends(db_conn)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    cursor: str | None = None,
) -> dict[str, Any]:
    rows, next_c = q.list_sim_orders(conn, limit=limit, cursor=cursor)
    return wrap(
        rows,
        data_as_of=datetime.now(HCM),
        mode="REPLAY",
        source="NEO",
        quality="OK" if rows else "NO_DATA",
        next_cursor=next_c,
    )


@router.get("/sim/orders/{order_id}")
def get_order(
    order_id: int,
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    row = q.get_sim_order(conn, order_id=order_id)
    if not row:
        raise HTTPException(status_code=404, detail="Unknown order_id")
    pretrade = row.get("pretrade")
    if isinstance(pretrade, str):
        import json

        try:
            pretrade = json.loads(pretrade)
        except json.JSONDecodeError:
            pretrade = {}
    pch = pretrade.get("config_hash") if isinstance(pretrade, dict) else None
    return wrap(
        row,
        data_as_of=row.get("decision_ts"),
        mode="REPLAY",
        source="NEO",
        quality="OK",
        run_id=str(row.get("run_id")) if row.get("run_id") else None,
        engine_config_hash=active_engine_config_hash(),
        pretrade_config_hash=str(pch) if pch else None,
    )
