"""DQ invariants for sim orders / reserves (order-42 overnight corruption)."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.common.clock import session_date_of
from undercurrent.dq.types import Issue
from undercurrent.execution.pretrade import default_paths, load_limits
from undercurrent.execution.replay_semantics import order_is_gtc
from undercurrent.risk.portfolio_ledger import session_start


def check_holding_weight_breach(
    conn: Connection,
    *,
    session_date: date,
    portfolio_code: str = "sim_default",
) -> list[Issue]:
    """WARN when any holding weight exceeds post_trade_weight.reject (FORMULAS §C6 / §R)."""
    from undercurrent.store import queries as q

    limits = load_limits(default_paths()[0])
    cap = float(limits.post_trade_weight.reject)
    snap = q.portfolio_snapshot(conn, code=portfolio_code, on_date=session_date)
    if not snap:
        return []
    issues: list[Issue] = []
    for h in snap.get("holdings") or []:
        w = h.get("weight")
        if w is None:
            continue
        try:
            wf = float(w)
        except (TypeError, ValueError):
            continue
        if wf > cap + 1e-12:
            issues.append(
                Issue(
                    issue_type="HOLDING_WEIGHT_BREACH",
                    severity="WARN",
                    session_date=session_date,
                    symbol=str(h.get("symbol") or ""),
                    details={
                        "weight": wf,
                        "reject_cap": cap,
                        "qty": h.get("qty"),
                        "mtm_vnd": h.get("mtm_vnd"),
                        "message": (
                            f"holding weight {wf:.1%} exceeds reject cap {cap:.0%}"
                        ),
                    },
                    source="risk",
                )
            )
    return issues


def check_sim_ledger_invariants(
    conn: Connection,
    *,
    session_date: date,
    portfolio_id: int | None = None,
) -> list[Issue]:
    """ERROR: orphan buy reserve, or overnight WORKING day-order without GTC.

    - Open buy reserve (reserve_cash_vnd > 0) with status ≠ WORKING on ``session_date``
      context → ORPHAN_BUY_RESERVE.
    - WORKING with decision_date < D and no GTC → OVERNIGHT_DAY_ORDER.
    """
    issues: list[Issue] = []
    start = session_start(session_date)
    params: dict[str, Any] = {"start": start}
    pid_extra = ""
    if portfolio_id is not None:
        pid_extra = " AND portfolio_id = :pid"
        params["pid"] = portfolio_id

    # Overnight WORKING without GTC
    rows = conn.execute(
        text(
            f"""
            SELECT order_id, decision_ts, arrival_ts, status, pretrade,
                   reserve_cash_vnd, reserve_qty, symbol
            FROM exec.sim_order
            WHERE research_mode = FALSE
              AND arrival_ts < :start
              {pid_extra}
            """
        ),
        params,
    ).mappings().all()
    for r in rows:
        status = str(r["status"] or "")
        dts = r.get("decision_ts") or r.get("arrival_ts")
        if status == "WORKING" and dts is not None:
            if session_date_of(dts) < session_date and not order_is_gtc(r):  # type: ignore[arg-type]
                oid = int(r["order_id"])
                issues.append(
                    Issue(
                        issue_type="OVERNIGHT_DAY_ORDER",
                        severity="ERROR",
                        session_date=session_date,
                        # Natural key includes symbol — disambiguate per order
                        symbol=f"{r.get('symbol') or 'NA'}#{oid}",
                        details={
                            "order_id": oid,
                            "decision_ts": (
                                dts.isoformat()
                                if hasattr(dts, "isoformat")
                                else str(dts)
                            ),
                            "message": (
                                "WORKING day order must not carry overnight (no GTC)"
                            ),
                        },
                        source="sim_ledger",
                    )
                )
        # Orphan reserve: cash reserved but order not WORKING
        cash = float(r.get("reserve_cash_vnd") or 0)
        if cash > 0 and status != "WORKING":
            oid = int(r["order_id"])
            issues.append(
                Issue(
                    issue_type="ORPHAN_BUY_RESERVE",
                    severity="ERROR",
                    session_date=session_date,
                    symbol=f"{r.get('symbol') or 'NA'}#{oid}",
                    details={
                        "order_id": oid,
                        "status": status,
                        "reserve_cash_vnd": cash,
                        "message": "buy reserve with no WORKING order",
                    },
                    source="sim_ledger",
                )
            )
    return issues
