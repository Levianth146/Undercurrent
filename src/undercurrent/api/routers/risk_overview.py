"""GET /v1/risk/overview — read-only risk summary for the Risk workspace (B1b).

Assembles existing data only: ledger weights vs configs/limits.yaml caps
(FORMULAS §C6 post_trade_weight), pre-trade REJECT audit rows, A/B alerts on
held symbols up to the slot, and cash / T+2 constraints from the ledger.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.api.params import Slot
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.execution.pretrade import default_paths, load_limits
from undercurrent.risk.portfolio_ledger import session_start
from undercurrent.store import queries as q

router = APIRouter(tags=["risk"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")
_CHECK_RE = re.compile(r"name='([A-Z0-9_]+)', severity='([A-Z]+)'")


def _weight_level(weight: float | None, warn: float, reject: float) -> str:
    if weight is None:
        return "UNKNOWN"
    if weight >= reject:
        return "REJECT"
    if weight >= warn:
        return "WARN"
    return "OK"


def _rejecting_checks(checks: Any) -> list[str]:
    out: list[str] = []
    for c in checks if isinstance(checks, list) else []:
        if isinstance(c, dict):
            if str(c.get("severity") or "").upper() == "REJECT":
                out.append(str(c.get("name") or ""))
        elif isinstance(c, str):
            m = _CHECK_RE.search(c)
            if m and m.group(2) == "REJECT":
                out.append(m.group(1))
    return [n for n in out if n]


@router.get("/risk/overview")
def get_risk_overview(
    conn: Annotated[Connection, Depends(db_conn)],
    date_: Annotated[date, Query(alias="date")],
    at: Annotated[Slot | None, Query(description="Slot HH:MM Asia/Ho_Chi_Minh")] = None,
    portfolio: Annotated[str, Query()] = "sim_default",
) -> dict[str, Any]:
    from undercurrent.api.json_fmt import normalize_tree

    snap = q.portfolio_snapshot(conn, code=portfolio, on_date=date_, at=at)
    if snap is None:
        raise HTTPException(status_code=404, detail="Unknown portfolio code")
    limits_path, _, _ = default_paths()
    cap = load_limits(limits_path).post_trade_weight
    as_of = datetime.fromisoformat(str(snap["as_of"]))
    sell_res = (snap.get("reserves") or {}).get("sell_qty") or {}

    weights = []
    for h in snap["holdings"]:
        w = h.get("weight")
        weights.append(
            {
                "symbol": h["symbol"],
                "qty": h["qty"],
                "qty_settled": h["qty_settled"],
                "unsettled_qty": h["unsettled_qty"],
                "sellable_qty": max(0, int(h["qty_settled"]) - int(sell_res.get(h["symbol"], 0))),
                "mtm_vnd": h.get("mtm_vnd"),
                "weight": w,
                "level": _weight_level(w, cap.warn, cap.reject),
            }
        )
    weights.sort(key=lambda r: -(r["weight"] or 0.0))
    held = [str(r["symbol"]) for r in weights]

    rej_rows = conn.execute(
        text(
            """
            SELECT DISTINCT ON (after_state->>'result_hash')
                   after_state->>'data_as_of' AS as_of,
                   after_state->'inputs_echo'->>'symbol' AS symbol,
                   after_state->'inputs_echo'->>'side' AS side,
                   after_state->'inputs_echo'->>'notional_vnd' AS notional_vnd,
                   after_state->'inputs_echo'->>'quantity' AS quantity,
                   after_state->'checks' AS checks
            FROM ops.audit_log
            WHERE action = 'PRETRADE'
              AND after_state->>'overall' = 'REJECT'
              AND after_state->'inputs_echo'->>'portfolio' = :code
              AND (after_state->>'data_as_of')::timestamptz >= :start
              AND (after_state->>'data_as_of')::timestamptz <= :as_of
            ORDER BY after_state->>'result_hash', log_id DESC
            """
        ),
        {"code": portfolio, "start": session_start(date_), "as_of": as_of},
    ).mappings().all()
    pretrade_rejects = sorted(
        (
            {
                "as_of": r["as_of"],
                "symbol": r["symbol"],
                "side": r["side"],
                "notional_vnd": r["notional_vnd"],
                "quantity": int(r["quantity"]) if r["quantity"] else None,
                "reject_checks": _rejecting_checks(r["checks"]),
            }
            for r in rej_rows
        ),
        key=lambda r: str(r["as_of"]),
        reverse=True,
    )[:50]

    alerts: list[dict[str, Any]] = []
    if held:
        alerts = [
            dict(r)
            for r in conn.execute(
                text(
                    """
                    SELECT ts, symbol, module, alert_type, severity, side, ended_at
                    FROM analytics.alert
                    WHERE session_date = :d AND config_hash = :h
                      AND module IN ('A', 'B')
                      AND symbol = ANY(:syms)
                      AND ts <= :as_of
                    ORDER BY ts DESC
                    LIMIT 100
                    """
                ),
                {"d": date_, "h": active_engine_config_hash(), "syms": held, "as_of": as_of},
            ).mappings()
        ]

    cash = Decimal(str(snap["cash_vnd"]))
    buy_reserve = Decimal(str((snap.get("reserves") or {}).get("buy_cash_vnd") or 0))
    payload = {
        "portfolio": portfolio,
        "date": date_.isoformat(),
        "as_of": snap["as_of"],
        "snapshot_label": snap["snapshot_label"],
        "limits": {"weight": {"warn": cap.warn, "reject": cap.reject}},
        "weights": weights,
        "pretrade_rejects": pretrade_rejects,
        "alerts": alerts,
        "cash": {
            "cash_vnd": str(cash),
            "nav_vnd": snap["nav_vnd"],
            "buy_reserve_vnd": str(buy_reserve),
            "available_vnd": str(cash - buy_reserve),
        },
        "settlement": snap["settlement_calendar"],
    }
    return wrap(
        normalize_tree(payload),
        data_as_of=as_of,
        mode="REPLAY",
        source="NEO",
        quality="OK",
        engine_config_hash=active_engine_config_hash(),
    )
