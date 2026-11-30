"""GET /v1/portfolio/{code}."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.api.params import Slot
from undercurrent.store import queries as q

router = APIRouter(tags=["portfolio"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


@router.get("/portfolio/{code}")
def get_portfolio(
    code: str,
    conn: Annotated[Connection, Depends(db_conn)],
    date_: Annotated[date, Query(alias="date")],
    at: Annotated[Slot | None, Query(description="Slot HH:MM Asia/Ho_Chi_Minh")] = None,
) -> dict[str, Any]:
    snap = q.portfolio_snapshot(conn, code=code, on_date=date_, at=at)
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
    at: Annotated[Slot | None, Query(description="Slot HH:MM — ledger fills ≤ this clock")] = None,
) -> dict[str, Any]:
    """NAV/weight history, daily P&L (MTM ± cash flows), cash ledger."""
    from decimal import Decimal

    from sqlalchemy import text

    from undercurrent.execution.integrity import active_engine_config_hash
    from undercurrent.risk.daily_pnl import daily_nav_pnl, daily_symbol_pnl

    sessions, _ = q.list_session_summaries(conn, limit=30)
    dates = sorted(
        (date.fromisoformat(s["session_date"]) for s in sessions if s.get("session_date")),
        reverse=False,
    )
    dates = [d for d in dates if d <= date_]

    # Fills first — needed for daily P&L cash legs + ledger flows
    fills_by_day_sym: dict[tuple[str, str], dict[str, Decimal]] = {}
    fills_by_day: dict[str, list[dict[str, Any]]] = {}
    port_row = conn.execute(
        text("SELECT portfolio_id FROM risk.portfolio WHERE code = :c"),
        {"c": code},
    ).mappings().first()
    if port_row:
        pid = int(port_row["portfolio_id"])
        chash = active_engine_config_hash()
        # When `at` is set, include fills on date_ only up to that HH:MM (HCM).
        at_filter = ""
        fill_params: dict[str, Any] = {"p": pid, "d": date_, "h": chash}
        if at:
            # Slot HH:MM means as-of that clock (inclusive of :00 only) —
            # NOT the whole minute (HH:MI <= at would pull 14:25:01..59).
            # Use to_timestamp — avoid ':00' literal (SQLAlchemy bind clash).
            # timestamp AT TIME ZONE zone = wall clock in that zone → timestamptz
            at_filter = """
                  AND f.ts <= (
                    (CAST(:d AS text) || ' ' || :at)::timestamp
                    AT TIME ZONE 'Asia/Ho_Chi_Minh'
                  )
            """
            fill_params["at"] = at
        fill_rows = conn.execute(
            text(
                f"""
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
                  {at_filter}
                GROUP BY 1, 2, 3
                ORDER BY 3, 1
                """
            ),
            fill_params,
        ).mappings().all()
        for fr in fill_rows:
            sd = fr["session_date"]
            sd_s = sd.isoformat() if hasattr(sd, "isoformat") else str(sd)
            sym = str(fr.get("symbol") or "")
            notional = Decimal(str(fr.get("notional_vnd") or 0))
            fee = Decimal(str(fr.get("fee_vnd") or 0))
            side = str(fr.get("side") or "")
            key = (sd_s, sym)
            bucket = fills_by_day_sym.setdefault(
                key,
                {
                    "buy_notional": Decimal(0),
                    "sell_notional": Decimal(0),
                    "fees": Decimal(0),
                },
            )
            qty_i = int(fr["qty"] or 0)
            avg_px = (notional / qty_i) if qty_i else None
            if side == "BUY":
                bucket["buy_notional"] += notional
                cash_s = str(-notional)
            else:
                bucket["sell_notional"] += notional
                cash_s = str(notional)
            bucket["fees"] += fee
            day_flows = fills_by_day.setdefault(sd_s, [])
            day_flows.append(
                {
                    "kind": "buy" if side == "BUY" else "sell",
                    "session_date": sd_s,
                    "symbol": sym,
                    "side": side,
                    "qty": qty_i,
                    "avg_px": str(avg_px) if avg_px is not None else None,
                    "cash_vnd": cash_s,
                }
            )
            if fee != 0:
                fee_s = str(-fee) if fee > 0 else str(fee)
                day_flows.append(
                    {
                        "kind": "fee",
                        "session_date": sd_s,
                        "symbol": sym,
                        "side": side,
                        "cash_vnd": fee_s,
                    }
                )

    nav_history: list[dict[str, Any]] = []
    weight_history: list[dict[str, Any]] = []
    prev_mtm: dict[str, Decimal] = {}
    prev_nav: Decimal | None = None
    daily_pnl: list[dict[str, Any]] = []
    cash_ledger: list[dict[str, Any]] = []
    # Opening(D) = previous close cash; identity: open(D)+Σflows(D)=open(D+1)
    prev_close_cash: Decimal | None = None
    t2_seen: set[tuple[str, str, str, int]] = set()

    for d in dates:
        # When `at` is set, mark the requested day at that clock so symbol P&L
        # uses MTM≤slot with fills≤slot (not EOD MTM + partial buys → fake +P&L).
        snap_at = at if (at and d == date_) else None
        snap = q.portfolio_snapshot(conn, code=code, on_date=d, at=snap_at)
        if not snap:
            continue
        nav = snap.get("nav_vnd")
        cash = snap.get("cash_vnd")
        try:
            close_cash = Decimal(str(cash)) if cash is not None else None
        except Exception:  # noqa: BLE001
            close_cash = None
        try:
            nav_d = Decimal(str(nav)) if nav is not None else None
        except Exception:  # noqa: BLE001
            nav_d = None
        nav_history.append(
            {"session_date": d.isoformat(), "nav_vnd": nav, "cash_vnd": cash}
        )
        holdings = snap.get("holdings") or []
        row_w: dict[str, Any] = {"session_date": d.isoformat()}
        pnl_day: list[dict[str, Any]] = []
        sd_s = d.isoformat()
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
                flow = fills_by_day_sym.get(
                    (sd_s, sym),
                    {
                        "buy_notional": Decimal(0),
                        "sell_notional": Decimal(0),
                        "fees": Decimal(0),
                    },
                )
                pnl = daily_symbol_pnl(
                    mtm_start=prev_mtm[sym],
                    mtm_end=mtm_d,
                    buy_notional=flow["buy_notional"],
                    sell_notional=flow["sell_notional"],
                    fees=flow["fees"],
                )
                pnl_day.append(
                    {
                        "symbol": sym,
                        "pnl_vnd": str(pnl),
                        "mtm_vnd": str(mtm_d),
                    }
                )
            if mtm_d is not None:
                prev_mtm[sym] = mtm_d
        weight_history.append(row_w)
        day_entry: dict[str, Any] = {"session_date": sd_s, "by_symbol": pnl_day}
        if prev_nav is not None and nav_d is not None:
            # Day P&L = NAV_end − NAV_start − external cash (no external in sim)
            day_entry["day_pnl_vnd"] = str(
                daily_nav_pnl(nav_start=prev_nav, nav_end=nav_d, external_cash=0)
            )
            day_entry["nav_start"] = str(prev_nav)
            day_entry["nav_end"] = str(nav_d)
        if pnl_day or "day_pnl_vnd" in day_entry:
            daily_pnl.append(day_entry)
        if nav_d is not None:
            prev_nav = nav_d

        # Opening = previous close (not today's EOD cash)
        opening = prev_close_cash
        if opening is None and close_cash is not None:
            # First session in history: back out today's flows from EOD cash
            flow_sum = Decimal(0)
            for flow_row in fills_by_day.get(sd_s, []):
                try:
                    flow_sum += Decimal(str(flow_row.get("cash_vnd") or 0))
                except Exception:  # noqa: BLE001
                    pass
            opening = close_cash - flow_sum
        if opening is not None:
            cash_ledger.append(
                {
                    "kind": "opening_cash",
                    "session_date": sd_s,
                    "cash_vnd": str(opening),
                }
            )
        for flow_row in fills_by_day.get(sd_s, []):
            cash_ledger.append(flow_row)
        # T+2 once per trade (trade_date == this session), not every calendar day
        for lot in snap.get("settlement_calendar") or []:
            td = str(lot.get("trade_date") or "")
            if td and td != sd_s:
                continue
            key_t2 = (
                td or sd_s,
                str(lot.get("symbol") or ""),
                str(lot.get("side") or ""),
                int(lot.get("qty") or 0),
            )
            if key_t2 in t2_seen:
                continue
            t2_seen.add(key_t2)
            qty_t2 = int(lot.get("qty") or 0)
            # At a clock slot, pending T+2 qty tracks fills ≤ slot (not EOD lot).
            if at:
                side_lot = str(lot.get("side") or "").upper()
                sym_lot = str(lot.get("symbol") or "")
                filled = 0
                for flow in fills_by_day.get(sd_s, []):
                    if str(flow.get("symbol") or "") != sym_lot:
                        continue
                    if str(flow.get("side") or "").upper() != side_lot:
                        continue
                    if flow.get("kind") in ("buy", "sell", "BUY", "SELL"):
                        filled += int(flow.get("qty") or 0)
                if filled:
                    qty_t2 = filled
            cash_ledger.append(
                {
                    "kind": "T+2_pending",
                    "session_date": sd_s,
                    "symbol": lot.get("symbol"),
                    "side": lot.get("side"),
                    "qty": qty_t2,
                    "settle_on": lot.get("settle_on"),
                    "trade_date": lot.get("trade_date") or sd_s,
                    "note": "Chờ thanh toán T+2 (chưa ghi nhận tiền)",
                }
            )
        if close_cash is not None:
            prev_close_cash = close_cash

    def _ledger_key(x: dict[str, Any]) -> tuple[str, int, str, str]:
        kind = str(x.get("kind") or "")
        kind_rank = 0 if kind == "opening_cash" else 1
        return (
            str(x.get("session_date") or ""),
            kind_rank,
            kind,
            str(x.get("symbol") or ""),
        )

    cash_ledger.sort(key=_ledger_key)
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
