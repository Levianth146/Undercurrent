"""FORMULAS §S3 — transaction cost analysis for simulated fills."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Any, Literal  # noqa: I001 — Any used by main() fill grouping

from undercurrent.execution.simulator import FillSlice, Side

OPEN_LOOP_BIAS_NOTE = (
    "Open-loop replay: realized IS lacks permanent impact and is biased low "
    "vs the square-root forecast; virtual-book depletion is the only feedback."
)


@dataclass(frozen=True, slots=True)
class TCAReport:
    P_dec: Decimal
    P_arr: Decimal
    P_exec: Decimal | None
    IS_bps: float | None
    Delay_bps: float
    Arrival_bps: float | None
    Fee_bps: float | None
    Opp_bps: float
    phantom_refused_qty: int
    phantom_refused_vnd: Decimal
    refused_at_pull_qty: int
    refused_at_pull_vnd: Decimal
    refused_cancel_qty: int
    refused_cancel_vnd: Decimal
    forecast_impact_bps: tuple[float, float]
    forecast_result_hash: str | None
    filled_qty: int
    unfilled_qty: int
    status: Literal["FILLED", "PARTIAL_EOD"]
    open_loop_bias_note: str
    tca_hash: str
    bronze_refs: tuple[str, ...] = ()


def _s(side: Side) -> float:
    return 1.0 if side == "BUY" else -1.0


def fill_vwap(fills: list[FillSlice]) -> Decimal | None:
    if not fills:
        return None
    notional = sum((f.px * Decimal(f.qty) for f in fills), Decimal(0))
    qty = sum(f.qty for f in fills)
    if qty <= 0:
        return None
    return notional / Decimal(qty)


def build_tca(
    *,
    side: Side,
    qty: int,
    fills: list[FillSlice],
    p_dec: Decimal,
    p_arr: Decimal,
    p_end: Decimal,
    status: Literal["FILLED", "PARTIAL_EOD"],
    phantom_refused_qty: int,
    phantom_refused_vnd: Decimal,
    forecast_impact_bps: tuple[float, float],
    forecast_result_hash: str | None = None,
    refused_at_pull_qty: int = 0,
    refused_at_pull_vnd: Decimal = Decimal(0),
    refused_cancel_qty: int | None = None,
    refused_cancel_vnd: Decimal | None = None,
) -> TCAReport:
    """FORMULAS §S3 (+ PHANTOM_REFUSED split, open-loop note)."""
    s = _s(side)
    filled = sum(f.qty for f in fills)
    unfilled = max(0, qty - filled)
    p_exec = fill_vwap(fills)
    delay = s * float((p_arr - p_dec) / p_dec) * 1e4
    is_bps: float | None = None
    arrival: float | None = None
    fee_bps: float | None = None
    if p_exec is not None and filled > 0:
        is_bps = s * float((p_exec - p_dec) / p_dec) * 1e4
        arrival = s * float((p_exec - p_arr) / p_arr) * 1e4
        fee_sum = sum((f.fee_vnd for f in fills), Decimal(0))
        notional = p_exec * Decimal(filled)
        fee_bps = float(fee_sum / notional) * 1e4 if notional > 0 else 0.0
    opp = 0.0
    if unfilled > 0 and qty > 0:
        opp = s * float((p_end - p_dec) / p_dec) * (unfilled / qty) * 1e4
    pull_q = int(refused_at_pull_qty)
    pull_v = Decimal(refused_at_pull_vnd)
    if refused_cancel_qty is None:
        cancel_q = max(0, int(phantom_refused_qty) - pull_q)
    else:
        cancel_q = int(refused_cancel_qty)
    if refused_cancel_vnd is None:
        cancel_v = Decimal(phantom_refused_vnd) - pull_v
        if cancel_v < 0:
            cancel_v = Decimal(0)
    else:
        cancel_v = Decimal(refused_cancel_vnd)
    refs = tuple(r for f in fills if (r := f.bronze_ref) is not None)
    payload: dict[str, Any] = {
        "P_dec": str(p_dec),
        "P_arr": str(p_arr),
        "P_exec": None if p_exec is None else str(p_exec),
        "IS_bps": is_bps,
        "Delay_bps": delay,
        "Arrival_bps": arrival,
        "Fee_bps": fee_bps,
        "Opp_bps": opp,
        "phantom_refused_qty": phantom_refused_qty,
        "phantom_refused_vnd": str(phantom_refused_vnd),
        "refused_at_pull_qty": pull_q,
        "refused_at_pull_vnd": str(pull_v),
        "refused_cancel_qty": cancel_q,
        "refused_cancel_vnd": str(cancel_v),
        "forecast_impact_bps": list(forecast_impact_bps),
        "forecast_result_hash": forecast_result_hash,
        "filled_qty": filled,
        "unfilled_qty": unfilled,
        "status": status,
        "open_loop_bias_note": OPEN_LOOP_BIAS_NOTE,
        "bronze_refs": list(refs),
    }
    # Content hash: strip run-scoped keys if ever injected; payload has none today.
    from undercurrent.common.content_hash import norm_content

    raw = json.dumps(
        norm_content(payload), sort_keys=True, separators=(",", ":")
    ).encode()
    tca_hash = hashlib.sha256(raw).hexdigest()
    return TCAReport(
        P_dec=p_dec,
        P_arr=p_arr,
        P_exec=p_exec,
        IS_bps=is_bps,
        Delay_bps=delay,
        Arrival_bps=arrival,
        Fee_bps=fee_bps,
        Opp_bps=opp,
        phantom_refused_qty=phantom_refused_qty,
        phantom_refused_vnd=phantom_refused_vnd,
        refused_at_pull_qty=pull_q,
        refused_at_pull_vnd=pull_v,
        refused_cancel_qty=cancel_q,
        refused_cancel_vnd=cancel_v,
        forecast_impact_bps=forecast_impact_bps,
        forecast_result_hash=forecast_result_hash,
        filled_qty=filled,
        unfilled_qty=unfilled,
        status=status,
        open_loop_bias_note=OPEN_LOOP_BIAS_NOTE,
        tca_hash=tca_hash,
        bronze_refs=refs,
    )


def tca_to_dict(report: TCAReport) -> dict[str, Any]:
    d = asdict(report)
    d["P_dec"] = str(report.P_dec)
    d["P_arr"] = str(report.P_arr)
    d["P_exec"] = None if report.P_exec is None else str(report.P_exec)
    d["phantom_refused_vnd"] = str(report.phantom_refused_vnd)
    d["refused_at_pull_vnd"] = str(report.refused_at_pull_vnd)
    d["refused_cancel_vnd"] = str(report.refused_cancel_vnd)
    d["forecast_impact_bps"] = list(report.forecast_impact_bps)
    d["bronze_refs"] = list(report.bronze_refs)
    return d


def main(argv: list[str] | None = None) -> int:
    """Print fills / PHANTOM_REFUSED / §S3 TCA vs F006 forecast for one sim order."""
    import argparse
    import sys
    from collections import defaultdict
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from undercurrent.store import repositories as repos
    from undercurrent.store.db import make_engine

    HCM = ZoneInfo("Asia/Ho_Chi_Minh")
    p = argparse.ArgumentParser(prog="undercurrent-tca")
    p.add_argument("--order-id", type=int, required=True)
    args = p.parse_args(argv)

    print("Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.")
    try:
        eng = make_engine()
    except Exception as exc:  # noqa: BLE001
        print(f"db unavailable: {exc}", file=sys.stderr)
        return 3

    with eng.connect() as conn:
        order = repos.load_sim_order(conn, args.order_id)
        if order is None:
            print(f"order_id={args.order_id} not found", file=sys.stderr)
            return 2
        fills = repos.load_sim_fills(conn, args.order_id)

    pretrade = order.get("pretrade") or {}
    if isinstance(pretrade, str):
        pretrade = json.loads(pretrade)
    tca = order.get("tca") or {}
    if isinstance(tca, str):
        tca = json.loads(tca)

    forecast = None
    if isinstance(pretrade, dict):
        forecast = pretrade.get("impact_bps")
    if forecast is None and isinstance(tca, dict):
        forecast = tca.get("forecast_impact_bps")

    print(
        f"order_id={order['order_id']} {order['symbol']} {order['side']} "
        f"qty={order['qty']} status={order['status']} gate={order.get('gate_overall')}"
    )
    by_min: dict[str, list[Any]] = defaultdict(list)
    for f in fills:
        ts = f["ts"]
        if isinstance(ts, datetime):
            key = ts.astimezone(HCM).strftime("%Y-%m-%d %H:%M")
        else:
            key = str(ts)[:16]
        by_min[key].append(f)
    from decimal import Decimal

    from undercurrent.execution.format_out import fmt_bps, fmt_price, fmt_vnd

    print("## fills per minute")
    if not by_min:
        print("(none)")
    for minute in sorted(by_min):
        rows = by_min[minute]
        qty = sum(int(r["qty"]) for r in rows)
        notional = sum(float(r["px"]) * int(r["qty"]) for r in rows)
        vwap = notional / qty if qty else 0.0
        print(f"  {minute}: qty={qty} vwap={fmt_price(Decimal(str(vwap)))} n_slices={len(rows)}")

    phant_q = tca.get("phantom_refused_qty") if isinstance(tca, dict) else None
    phant_v = tca.get("phantom_refused_vnd") if isinstance(tca, dict) else None
    pull_q = tca.get("refused_at_pull_qty") if isinstance(tca, dict) else None
    pull_v = tca.get("refused_at_pull_vnd") if isinstance(tca, dict) else None
    cancel_q = tca.get("refused_cancel_qty") if isinstance(tca, dict) else None
    cancel_v = tca.get("refused_cancel_vnd") if isinstance(tca, dict) else None
    print(
        f"## PHANTOM_REFUSED total qty={phant_q} vnd={fmt_vnd(phant_v)}"
    )
    print(f"  refused_at_pull qty={pull_q} vnd={fmt_vnd(pull_v)}")
    print(f"  refused_cancel qty={cancel_q} vnd={fmt_vnd(cancel_v)}")
    print("## §S3 TCA")
    _bps_keys = {"IS_bps", "Delay_bps", "Arrival_bps", "Fee_bps", "Opp_bps"}
    _px_keys = {"P_dec", "P_arr", "P_exec", "P_end"}
    if isinstance(tca, dict) and tca:
        for k in (
            "IS_bps",
            "Delay_bps",
            "Arrival_bps",
            "Fee_bps",
            "Opp_bps",
            "P_dec",
            "P_exec",
            "filled_qty",
            "unfilled_qty",
            "refused_at_pull_qty",
            "refused_cancel_qty",
            "tca_hash",
            "open_loop_bias_note",
        ):
            if k not in tca:
                continue
            v = tca[k]
            if k in _bps_keys:
                print(f"  {k}={fmt_bps(float(v) if v is not None else None)}")
            elif k in _px_keys:
                print(f"  {k}={fmt_price(Decimal(str(v)) if v is not None else None)}")
            else:
                print(f"  {k}={v}")
    else:
        print("  (no tca payload on order — run engine after submit)")
    if isinstance(forecast, (list, tuple)) and len(forecast) >= 2:
        print(
            f"## F006 forecast impact_bps="
            f"[{fmt_bps(float(forecast[0]))}, {fmt_bps(float(forecast[1]))}]"
        )
    else:
        print(f"## F006 forecast impact_bps={forecast}")
    if isinstance(tca, dict) and tca.get("IS_bps") is not None and forecast:
        lo, hi = float(forecast[0]), float(forecast[1])
        is_bps = float(tca["IS_bps"])
        inside = lo <= is_bps <= hi
        print(f"  realized IS={is_bps:.4f} vs [{lo:.4f}, {hi:.4f}] inside={inside}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "OPEN_LOOP_BIAS_NOTE",
    "TCAReport",
    "build_tca",
    "fill_vwap",
    "main",
    "tca_to_dict",
]
