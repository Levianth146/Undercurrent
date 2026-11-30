"""Simulated orders POST/GET — hash gate only (no F006 recompute on submit)."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import (
    active_pretrade_config_hash,
    db_conn,
    get_engine,
    load_pretrade_snapshot,
    mid_from_snapshot,
    verify_pretrade_inputs,
)
from undercurrent.api.envelope import wrap
from undercurrent.api.params import (
    AsOf,
    FillCursor,
    OrderCursor,
    PositiveDecimal,
    Quantity,
    Rho,
    Text,
)
from undercurrent.api.security import require_owner_api_key
from undercurrent.api.sim_gate import apply_live_portfolio_gate
from undercurrent.execution.cli import HCM, _parse_as_of, _submit_sim_order
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.execution.pretrade import (
    LimitCheck,
    PretradeResult,
    default_paths,
    load_fees,
    load_limits,
)
from undercurrent.ops.stage_run import mark_engine_dirty_from
from undercurrent.store import queries as q
from undercurrent.store import repositories as repos

router = APIRouter(tags=["sim-orders"])


class SimOrderBody(BaseModel):
    symbol: Text
    side: Literal["BUY", "SELL", "buy", "sell"]
    as_of: AsOf
    pretrade_result_hash: Text
    notional: PositiveDecimal | None = None
    qty: Quantity | None = Field(default=None, alias="quantity")
    portfolio: Text | None = None
    limit: PositiveDecimal | None = None
    rho: Rho | None = None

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
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "error": "UNKNOWN_PRETRADE",
                "message": "Unknown pretrade_result_hash (exact match required)",
            },
        )

    code = body.portfolio or "sim_default"
    active_pch = active_pretrade_config_hash(portfolio_code=code)
    verify_pretrade_inputs(
        snap,
        symbol=body.symbol,
        side=body.side,
        as_of=body.as_of,
        portfolio=code,
        notional=body.notional,
        qty=body.qty,
        active_pretrade_hash=active_pch,
    )
    mid = mid_from_snapshot(snap)
    result = _result_from_audit(snap)
    limits_p, fees_p, port_p = default_paths()
    limits = load_limits(limits_p)
    fees = load_fees(fees_p)
    as_of = _parse_as_of(body.as_of)
    if as_of is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": "AS_OF_REQUIRED", "message": "as_of required"},
        )
    session_d = as_of.astimezone(HCM).date()
    eng_hash = active_engine_config_hash()
    side_u: Literal["BUY", "SELL"] = "BUY" if body.side.upper() == "BUY" else "SELL"

    prow = conn.execute(
        text("SELECT portfolio_id FROM risk.portfolio WHERE code = :c"),
        {"c": code},
    ).mappings().first()
    if not prow:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "UNKNOWN_PORTFOLIO",
                "portfolio": code,
                "message": "Portfolio must already exist; API never creates portfolios",
            },
        )
    pid = int(prow["portfolio_id"])
    run_id = f"API-SUBMIT-{session_d.isoformat()}"
    rh = str(snap.get("result_hash") or body.pretrade_result_hash)

    # Idempotency: same pretrade_result_hash + portfolio → 409 + existing order.
    existing = repos.find_sim_order_by_pretrade_hash(
        conn, result_hash=rh, portfolio_id=pid
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": "DUPLICATE_PRETRADE",
                "order_id": int(existing["order_id"]),
                "status": existing.get("status"),
                "message": "Order already submitted for this pretrade_result_hash + portfolio",
            },
        )

    eng = get_engine()
    with eng.begin() as wconn:
        # Re-check inside the write txn to close the race window.
        again = repos.find_sim_order_by_pretrade_hash(
            wconn, result_hash=rh, portfolio_id=pid
        )
        if again is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error": "DUPLICATE_PRETRADE",
                    "order_id": int(again["order_id"]),
                    "status": again.get("status"),
                    "message": "Order already submitted for this pretrade_result_hash + portfolio",
                },
            )
        result = apply_live_portfolio_gate(
            result,
            conn=wconn,
            symbol=body.symbol.upper(),
            side=side_u,
            mid=mid,
            fees=fees,
            session_date=session_d,
            as_of=as_of,
            engine_config_hash=eng_hash,
            portfolio_id=pid,
            init_path=port_p,
        )
        repos.ensure_instrument(wconn, body.symbol.upper(), "HOSE", "EQUITY")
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
        mark_engine_dirty_from(wconn, from_date=session_d)
        order = q.get_sim_order(wconn, order_id=oid)

    return wrap(
        order,
        data_as_of=as_of,
        mode="REPLAY",
        source="NEO",
        quality="STALE",
        run_id=run_id,
        engine_config_hash=eng_hash,
        pretrade_config_hash=str(snap.get("config_hash") or result.config_hash),
        stage_hint={
            "engine_status": "dirty",
            "message": "Submit marked engine dirty from session date; re-run cycle",
        },
    )


@router.post("/sim/orders/{order_id}/cancel", dependencies=[Depends(require_owner_api_key)])
def cancel_sim_order(
    order_id: int,
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    """Cancel WORKING sim order with no fills; release reserves. Owner API key required."""
    eng = get_engine()
    try:
        with eng.begin() as wconn:
            order = repos.cancel_working_sim_order(wconn, order_id=order_id)
            # Decision session may need a clean ledger view on next cycle.
            dts = order.get("decision_ts")
            if dts is not None:
                session_d = dts.astimezone(HCM).date() if hasattr(dts, "astimezone") else None
                if session_d is not None:
                    mark_engine_dirty_from(wconn, from_date=session_d)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Unknown order_id") from exc
    except ValueError as exc:
        msg = str(exc)
        if msg.startswith("not_working"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error": "NOT_WORKING", "message": msg},
            ) from exc
        if msg == "has_fills":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error": "HAS_FILLS",
                    "message": "Cannot cancel order that already has fills",
                },
            ) from exc
        raise HTTPException(status_code=400, detail=msg) from exc

    return wrap(
        order,
        data_as_of=order.get("decision_ts"),
        mode="REPLAY",
        source="NEO",
        quality="OK",
        run_id=str(order.get("run_id")) if order.get("run_id") else None,
        engine_config_hash=active_engine_config_hash(),
        stage_hint={"message": "Order CANCELLED; reserves released"},
    )


@router.get("/sim/orders")
def list_orders(
    conn: Annotated[Connection, Depends(db_conn)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    cursor: OrderCursor | None = None,
) -> dict[str, Any]:
    from undercurrent.api.json_fmt import normalize_tree

    rows, next_c = q.list_sim_orders(conn, limit=limit, cursor=cursor)
    last_ts = None
    for r in rows:
        ts = r.get("decision_ts")
        if ts is not None and (last_ts is None or ts > last_ts):
            last_ts = ts
    return wrap(
        normalize_tree(rows),
        data_as_of=last_ts,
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
    from undercurrent.api.json_fmt import normalize_tree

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
    from undercurrent.api.quick_read import order_detail_quick_read

    pch = pretrade.get("config_hash") if isinstance(pretrade, dict) else None
    tca = row.get("tca") if isinstance(row.get("tca"), dict) else {}
    pre_d = pretrade if isinstance(pretrade, dict) else {}
    fills, _ = q.list_sim_fills(conn, order_id=order_id, limit=5000)
    # Peer compare for the known 42↔43 pair (below vs inside band).
    peer: dict[str, Any] | None = None
    if order_id in (42, 43):
        peer_id = 43 if order_id == 42 else 42
        peer_row = q.get_sim_order(conn, order_id=peer_id)
        if peer_row:
            p_pre = peer_row.get("pretrade")
            if isinstance(p_pre, str):
                import json

                try:
                    p_pre = json.loads(p_pre)
                except json.JSONDecodeError:
                    p_pre = {}
            peer = {
                **peer_row,
                "pretrade": p_pre if isinstance(p_pre, dict) else {},
                "tca": peer_row.get("tca") if isinstance(peer_row.get("tca"), dict) else {},
            }
    # Fill refuse_reason for UI grid when phantom refuse qty present
    if isinstance(tca, dict) and not tca.get("refused_reason") and not tca.get("refuse_reason"):
        rej = (
            tca.get("phantom_refused_qty")
            or tca.get("refused_at_pull_qty")
            or tca.get("refused_qty")
        )
        if rej is not None and float(rej) > 0:
            tca = {
                **tca,
                "refused_reason": "PHANTOM_REFUSED — thanh khoản ảo biến mất khi định khớp",
            }
    row = {
        **row,
        "tca": tca,
        "quick_read": order_detail_quick_read(
            tca, pre_d, order=row, fills=fills, peer=peer
        ),
    }
    return wrap(
        normalize_tree(row),
        data_as_of=row.get("decision_ts"),
        mode="REPLAY",
        source="NEO",
        quality="OK",
        run_id=str(row.get("run_id")) if row.get("run_id") else None,
        engine_config_hash=active_engine_config_hash(),
        pretrade_config_hash=str(pch) if pch else None,
    )

@router.get("/sim/orders/{order_id}/fills")
def list_order_fills(
    order_id: int,
    conn: Annotated[Connection, Depends(db_conn)],
    limit: Annotated[int, Query(ge=1, le=5000)] = 2000,
    cursor: FillCursor | None = None,
) -> dict[str, Any]:
    """All sim fills for an order (paginated; follow ``next_cursor`` until null)."""
    from undercurrent.api.json_fmt import normalize_tree

    exists = conn.execute(
        text("SELECT 1 FROM exec.sim_order WHERE order_id = :id"),
        {"id": order_id},
    ).first()
    if not exists:
        raise HTTPException(status_code=404, detail="Unknown order_id")
    items, next_c = q.list_sim_fills(
        conn, order_id=order_id, limit=limit, cursor=cursor
    )
    last_ts = items[-1].get("ts") if items else None
    return wrap(
        normalize_tree({"items": items, "order_id": order_id}),
        data_as_of=last_ts,
        mode="REPLAY",
        source="NEO",
        quality="OK" if items else "NO_DATA",
        next_cursor=next_c,
        engine_config_hash=active_engine_config_hash(),
    )
