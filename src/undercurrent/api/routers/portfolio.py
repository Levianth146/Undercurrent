"""GET /v1/portfolio/{code}."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.store import queries as q

router = APIRouter(tags=["portfolio"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


@router.get("/portfolio/{code}")
def get_portfolio(
    code: str,
    conn: Annotated[Connection, Depends(db_conn)],
    date_: Annotated[date, Query(alias="date")],
) -> dict[str, Any]:
    snap = q.portfolio_snapshot(conn, code=code, on_date=date_)
    if snap is None:
        raise HTTPException(status_code=404, detail="Unknown portfolio code")
    return wrap(
        snap,
        data_as_of=datetime.now(_HCM),
        mode="REPLAY",
        source="NEO",
        quality="OK",
    )


@router.get("/portfolio/{code}/analysis")
def portfolio_analysis(
    code: str,
    conn: Annotated[Connection, Depends(db_conn)],
    date_: Annotated[date, Query(alias="date")],
) -> dict[str, Any]:
    """NAV/weight history across sessions, daily MTM P&L by symbol, cash ledger."""
    from decimal import Decimal

    sessions, _ = q.list_session_summaries(conn, limit=30)
    # oldest → newest for charts
    dates = sorted(
        (date.fromisoformat(s["session_date"]) for s in sessions if s.get("session_date")),
        reverse=False,
    )
    # keep only sessions ≤ selected date
    dates = [d for d in dates if d <= date_]
    nav_history: list[dict[str, Any]] = []
    weight_history: list[dict[str, Any]] = []
    prev_mtm: dict[str, Decimal] = {}
    daily_pnl: list[dict[str, Any]] = []
    cash_ledger: list[dict[str, Any]] = []
    for d in dates:
        snap = q.portfolio_snapshot(conn, code=code, on_date=d)
        if not snap:
            continue
        nav = snap.get("nav_vnd")
        cash = snap.get("cash_vnd")
        nav_history.append(
            {"session_date": d.isoformat(), "nav_vnd": nav, "cash_vnd": cash}
        )
        holdings = snap.get("holdings") or []
        row_w: dict[str, Any] = {"session_date": d.isoformat()}
        pnl_day: list[dict[str, Any]] = []
        for h in holdings:
            sym = str(h.get("symbol") or "")
            w = h.get("weight")
            mtm = h.get("mtm_vnd")
            row_w[sym] = w
            try:
                mtm_d = Decimal(str(mtm)) if mtm is not None else None
            except Exception:  # noqa: BLE001
                mtm_d = None
            if mtm_d is not None and sym in prev_mtm:
                pnl_day.append(
                    {
                        "symbol": sym,
                        "pnl_vnd": str(mtm_d - prev_mtm[sym]),
                        "mtm_vnd": str(mtm_d),
                    }
                )
            if mtm_d is not None:
                prev_mtm[sym] = mtm_d
        weight_history.append(row_w)
        if pnl_day:
            daily_pnl.append({"session_date": d.isoformat(), "by_symbol": pnl_day})
        for lot in snap.get("settlement_calendar") or []:
            cash_ledger.append(
                {
                    "kind": "T+2_pending",
                    "session_date": d.isoformat(),
                    "symbol": lot.get("symbol"),
                    "side": lot.get("side"),
                    "qty": lot.get("qty"),
                    "cash_proceeds": lot.get("cash_proceeds"),
                    "settle_on": lot.get("settle_on"),
                    "trade_date": lot.get("trade_date"),
                }
            )
        # Opening cash as a ledger point
        if cash is not None:
            cash_ledger.append(
                {
                    "kind": "opening_cash",
                    "session_date": d.isoformat(),
                    "cash_vnd": cash,
                }
            )
    # Buys + fees from sim fills for this portfolio (≤ selected date)
    from sqlalchemy import text

    port_row = conn.execute(
        text("SELECT portfolio_id FROM risk.portfolio WHERE code = :c"),
        {"c": code},
    ).mappings().first()
    if port_row:
        from undercurrent.execution.integrity import active_engine_config_hash

        pid = int(port_row["portfolio_id"])
        chash = active_engine_config_hash()
        fill_rows = conn.execute(
            text(
                """
                SELECT o.symbol, o.side,
                       (f.ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS session_date,
                       sum(f.px * f.qty)::numeric AS notional_vnd,
                       sum(f.fee_vnd)::numeric AS fee_vnd,
                       sum(f.qty)::bigint AS qty
                FROM exec.sim_fill f
                JOIN exec.sim_order o ON o.order_id = f.order_id
                WHERE o.portfolio_id = :p
                  AND o.research_mode = FALSE
                  AND f.config_hash = :h
                  AND (f.ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date <= :d
                GROUP BY 1, 2, 3
                ORDER BY 3, 1
                """
            ),
            {"p": pid, "d": date_, "h": chash},
        ).mappings().all()
        for fr in fill_rows:
            sd = fr["session_date"]
            sd_s = sd.isoformat() if hasattr(sd, "isoformat") else str(sd)
            notional = fr.get("notional_vnd")
            fee = fr.get("fee_vnd")
            side = str(fr.get("side") or "")
            if side == "BUY" and notional is not None:
                cash_s = str(-notional)
            else:
                cash_s = str(notional or 0)
            cash_ledger.append(
                {
                    "kind": "buy" if side == "BUY" else "sell",
                    "session_date": sd_s,
                    "symbol": fr.get("symbol"),
                    "side": side,
                    "qty": int(fr["qty"] or 0),
                    "cash_vnd": cash_s,
                }
            )
            if fee is not None and float(fee) != 0:
                fee_s = str(-fee) if float(fee) > 0 else str(fee)
                cash_ledger.append(
                    {
                        "kind": "fee",
                        "session_date": sd_s,
                        "symbol": fr.get("symbol"),
                        "side": side,
                        "cash_vnd": fee_s,
                    }
                )

    def _ledger_key(x: dict[str, Any]) -> tuple[str, int, str, str]:
        # Opening balance first within each session_date; then by kind/symbol.
        kind = str(x.get("kind") or "")
        kind_rank = 0 if kind == "opening_cash" else 1
        return (
            str(x.get("session_date") or ""),
            kind_rank,
            kind,
            str(x.get("symbol") or ""),
        )

    cash_ledger.sort(key=_ledger_key)
    # Latest day pnl for table convenience
    latest_pnl = daily_pnl[-1]["by_symbol"] if daily_pnl else []
    return wrap(
        {
            "code": code,
            "as_of": date_.isoformat(),
            "nav_history": nav_history,
            "weight_history": weight_history,
            "daily_pnl": daily_pnl,
            "latest_pnl": latest_pnl,
            "cash_ledger": cash_ledger,
        },
        data_as_of=datetime.now(_HCM),
        mode="REPLAY",
        source="NEO",
        quality="OK" if nav_history else "NO_DATA",
    )
