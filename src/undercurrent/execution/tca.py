"""FORMULAS §S3 — transaction cost analysis for simulated fills."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Any, Literal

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
) -> TCAReport:
    """FORMULAS §S3 (+ PHANTOM_REFUSED, open-loop note)."""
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
        "forecast_impact_bps": list(forecast_impact_bps),
        "forecast_result_hash": forecast_result_hash,
        "filled_qty": filled,
        "unfilled_qty": unfilled,
        "status": status,
        "open_loop_bias_note": OPEN_LOOP_BIAS_NOTE,
        "bronze_refs": list(refs),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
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
    d["forecast_impact_bps"] = list(report.forecast_impact_bps)
    d["bronze_refs"] = list(report.bronze_refs)
    return d


__all__ = [
    "OPEN_LOOP_BIAS_NOTE",
    "TCAReport",
    "build_tca",
    "fill_vwap",
    "tca_to_dict",
]
