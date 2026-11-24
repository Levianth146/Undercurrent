"""F007 REPLAY semantics — recompute non-research day-D sim orders from scratch.

REPLAY(date D): every non-research order with decision_ts on D and a fillable
status (WORKING / FILLED / PARTIAL_EOD — not CANCELLED) is reset and
re-simulated in (arrival_ts, order_id) order. Owner-cancelled orders stay
CANCELLED across replays. Results replace per (order_id, config_hash) like
analytics.bar. LIVE: WORKING non-research only.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.common.clock import session_date_of
from undercurrent.execution.simulator import (
    SimOrderState,
    buy_reserve_vnd,
    p_hat_hi,
)

Mode = Literal["LIVE", "REPLAY"]
OrderRow = Mapping[str, Any]

# REJECTED never entered the fill path; research_mode is batch_eval-owned.
# CANCELLED is owner-final — do not resurrect on REPLAY.
_REPLAY_STATUSES = frozenset({"WORKING", "FILLED", "PARTIAL_EOD"})
_LIVE_STATUSES = frozenset({"WORKING"})


def _as_dict(pretrade: Any) -> dict[str, Any]:
    if pretrade is None:
        return {}
    if isinstance(pretrade, dict):
        return dict(pretrade)
    if isinstance(pretrade, str):
        loaded = json.loads(pretrade)
        return dict(loaded) if isinstance(loaded, dict) else {}
    return dict(pretrade)


def order_is_gtc(row: OrderRow) -> bool:
    """Explicit GTC flag in pretrade; default is day order (no overnight carry)."""
    pt = _as_dict(row.get("pretrade"))
    if pt.get("gtc") is True:
        return True
    tif = str(pt.get("time_in_force") or pt.get("tif") or "").upper()
    return tif == "GTC"


def should_carry_overnight(row: OrderRow, *, session_date: date) -> bool:
    """FORMULAS / F007 — day orders never carry overnight; GTC may.

    A WORKING order whose decision session is before ``session_date`` is
    overnight. Only GTC overnight rows continue; day orders must be
    PARTIAL_EOD/CANCELLED/FILLED on their decision day.
    """
    dts = row.get("decision_ts") or row.get("arrival_ts")
    if dts is None or not isinstance(dts, datetime):
        return False
    if session_date_of(dts) >= session_date:
        return True  # same-day WORKING
    return order_is_gtc(row)


def order_eligible_for_engine(
    row: OrderRow,
    *,
    mode: Mode,
    session_date: date,
) -> bool:
    """Whether a DB sim_order row should be loaded for this engine mode/date."""
    if bool(row.get("research_mode")):
        return False
    status = str(row.get("status") or "")
    if mode == "LIVE":
        return status in _LIVE_STATUSES
    # REPLAY: decision session must match D; status must be fillable
    if status not in _REPLAY_STATUSES:
        return False
    dts = row.get("decision_ts") or row.get("arrival_ts")
    if dts is None:
        return False
    if not isinstance(dts, datetime):
        return False
    return session_date_of(dts) == session_date


def initial_reserves_from_row(
    row: OrderRow,
    *,
    fee_rate: float,
) -> tuple[Decimal, int]:
    """Restore full reserve for a recompute (FORMULAS §S1b).

    WORKING rows keep remaining DB reserves (already full if never filled).
    Terminal rows rebuild: SELL = Q; BUY from pretrade VWAP_vis + I_hi.
    """
    side = str(row.get("side") or "BUY").upper()
    qty = int(row["qty"])
    status = str(row.get("status") or "")
    if status == "WORKING":
        cash = Decimal(str(row.get("reserve_cash_vnd") or 0))
        rqty = int(row.get("reserve_qty") or 0)
        return cash, rqty
    if side == "SELL":
        return Decimal(0), qty
    pt = _as_dict(row.get("pretrade"))
    impact = pt.get("impact_bps") or [0.0, 0.0]
    i_hi = float(impact[1] if len(impact) > 1 else 0.0)
    mid_raw = pt.get("VWAP_vis")
    if mid_raw is None:
        return Decimal(0), 0
    mid = Decimal(str(mid_raw))
    if mid <= 0:
        return Decimal(0), 0
    ph = p_hat_hi(mid_dec=mid, side="BUY", i_hi_bps=i_hi)
    return buy_reserve_vnd(qty=qty, p_hat=ph, fee_rate=fee_rate), 0


def reset_order_state_for_replay(
    row: OrderRow,
    *,
    fee_rate: float,
    default_rho: float = 0.10,
) -> SimOrderState:
    """Build a pristine WORKING SimOrderState (no fills/TCA) from a DB row."""
    arrival = row["arrival_ts"] or row["decision_ts"]
    decision = row.get("decision_ts") or arrival
    cash, rqty = initial_reserves_from_row(row, fee_rate=fee_rate)
    pt = _as_dict(row.get("pretrade"))
    impact = pt.get("impact_bps") or [0.0, 0.0]
    try:
        forecast = (float(impact[0]), float(impact[1]))
    except (TypeError, ValueError, IndexError):
        forecast = (0.0, 0.0)
    # Prefer column gate; fall back to pretrade.overall (CLI/API both persist it).
    gate = row.get("gate_overall") or pt.get("overall")
    return SimOrderState(
        order_id=int(row["order_id"]),
        symbol=str(row["symbol"]),
        side=str(row["side"]),  # type: ignore[arg-type]
        qty=int(row["qty"]),
        limit_px=(Decimal(str(row["limit_px"])) if row.get("limit_px") is not None else None),
        rho=float(row.get("participation") or default_rho),
        arrival_ts=arrival,
        decision_ts=decision,
        status="WORKING",
        research_mode=False,
        gate_overall=str(gate) if gate is not None else None,
        forecast_impact_bps=forecast,
        reserve_cash_vnd=cash,
        reserve_qty=rqty,
        reserve_initial_cash=cash,
        reserve_initial_qty=rqty,
        fills=[],
        filled_qty=0,
    )


def sort_orders_for_sim(orders: list[SimOrderState]) -> list[SimOrderState]:
    """Deterministic interval allocation order: (arrival_ts, order_id)."""
    return sorted(orders, key=lambda o: (o.arrival_ts, o.order_id))


def session_date_of_order(order: SimOrderState) -> date:
    ts = order.decision_ts or order.arrival_ts
    return session_date_of(ts)


def load_orders_for_mode(
    conn: Connection,
    *,
    mode: Mode,
    session_date: date,
) -> list[Any]:
    """Fetch candidate sim_order rows (filtering applied in Python for clarity)."""
    if mode == "LIVE":
        rows = list(
            conn.execute(
                text(
                    """
                    SELECT * FROM exec.sim_order
                    WHERE status = 'WORKING' AND research_mode = FALSE
                    ORDER BY arrival_ts, order_id
                    """
                )
            ).mappings()
        )
        return rows
    # REPLAY: pull non-research fillable statuses; filter decision_ts session in Python
    rows = list(
        conn.execute(
            text(
                """
                SELECT * FROM exec.sim_order
                WHERE research_mode = FALSE
                  AND status IN ('WORKING', 'FILLED', 'PARTIAL_EOD')
                ORDER BY arrival_ts, order_id
                """
            )
        ).mappings()
    )
    out: list[Any] = []
    for r in rows:
        if order_eligible_for_engine(
            dict(r), mode="REPLAY", session_date=session_date
        ):
            out.append(r)
    return out


def prepare_sim_orders_for_engine(
    conn: Connection,
    *,
    mode: Mode,
    session_date: date,
    fee_rate: float,
    default_rho: float = 0.10,
) -> list[SimOrderState]:
    """Load + reset (REPLAY) or load WORKING (LIVE); sorted for simulation."""
    rows = load_orders_for_mode(conn, mode=mode, session_date=session_date)
    if mode == "REPLAY":
        # Clear prior fills/TCA for this recompute pass (all configs' fills for these
        # orders are wiped at persist time per config_hash; status reset in memory).
        states = [
            reset_order_state_for_replay(r, fee_rate=fee_rate, default_rho=default_rho)
            for r in rows
        ]
        return sort_orders_for_sim(states)
    states = [
        reset_order_state_for_replay(r, fee_rate=fee_rate, default_rho=default_rho) for r in rows
    ]
    return sort_orders_for_sim(states)


def replace_sim_fills_for_config(
    conn: Connection,
    *,
    order_id: int,
    config_hash: str,
    fills: list[dict[str, Any]],
) -> None:
    """Replace fills for (order_id, config_hash) — same pattern as analytics.bar.

    Also drops legacy rows with empty config_hash when writing a non-empty hash
    (pre-migration fills).
    """
    conn.execute(
        text(
            """
            DELETE FROM exec.sim_fill
            WHERE order_id = :oid
              AND (config_hash = :h OR (:h <> '' AND config_hash = ''))
            """
        ),
        {"oid": order_id, "h": config_hash},
    )
    for row in fills:
        payload = dict(row)
        payload["config_hash"] = config_hash
        conn.execute(
            text(
                """
                INSERT INTO exec.sim_fill (order_id, ts, px, qty, fee_vnd, config_hash)
                VALUES (:order_id, :ts, :px, :qty, :fee_vnd, :config_hash)
                """
            ),
            payload,
        )


def clear_order_results_for_replay(
    conn: Connection,
    *,
    order_ids: list[int],
    config_hash: str,
) -> None:
    """At REPLAY start: drop prior fills for (order_id, config_hash); reset status/TCA."""
    if not order_ids:
        return
    for oid in order_ids:
        conn.execute(
            text(
                """
                DELETE FROM exec.sim_fill
                WHERE order_id = :oid AND config_hash = :h
                """
            ),
            {"oid": oid, "h": config_hash},
        )
        conn.execute(
            text(
                """
                UPDATE exec.sim_order
                SET status = 'WORKING', tca = NULL
                WHERE order_id = :oid
                  AND research_mode = FALSE
                  AND status IN ('WORKING', 'FILLED', 'PARTIAL_EOD')
                """
            ),
            {"oid": oid},
        )


__all__ = [
    "clear_order_results_for_replay",
    "initial_reserves_from_row",
    "load_orders_for_mode",
    "order_eligible_for_engine",
    "prepare_sim_orders_for_engine",
    "replace_sim_fills_for_config",
    "reset_order_state_for_replay",
    "session_date_of_order",
    "sort_orders_for_sim",
]
