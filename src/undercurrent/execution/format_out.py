"""§C7 display formatting — prices 2 dp, money integer VND, bps 2 dp, pct 4 dp."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from undercurrent.execution.pretrade import LimitCheck, PretradeResult


def fmt_price(x: Decimal | None) -> str | None:
    if x is None:
        return None
    return str(x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def fmt_vnd(x: Decimal | float | int | None) -> str | None:
    if x is None:
        return None
    from undercurrent.common.money import vnd_int

    return str(vnd_int(x))


def fmt_bps(x: float | None) -> float | None:
    if x is None:
        return None
    return round(float(x), 2)


def fmt_pct(x: float | None) -> float | None:
    if x is None:
        return None
    return round(float(x), 4)


_VND_KEYS = ("pulled_vnd", "wall_vnd_t0", "net_cancelled_vnd")


def result_to_json(r: PretradeResult) -> dict[str, Any]:
    integ = dict(r.integrity)
    for k in _VND_KEYS:
        if k in integ and integ[k] is not None:
            integ[k] = fmt_vnd(Decimal(str(integ[k])))
    walk_levels = []
    for i, row in enumerate(r.walk_levels):
        px = row[0]
        qty_taken = int(row[1])
        qty_visible = int(row[2]) if len(row) > 2 else qty_taken
        walk_levels.append(
            {
                "level": i + 1,
                "price": fmt_price(px) or str(px),
                "qty_taken": qty_taken,
                "qty_visible": qty_visible,
            }
        )
    return {
        "Q": r.Q,
        "Q_vis": r.Q_vis,
        "pct_vis": fmt_pct(r.pct_vis),
        "VWAP_vis": fmt_price(r.VWAP_vis),
        "cost_vis_bps": fmt_bps(r.cost_vis_bps),
        "walk_levels": walk_levels,
        "impact_bps": [fmt_bps(r.impact_bps[0]), fmt_bps(r.impact_bps[1])],
        "cost_vnd": [fmt_vnd(r.cost_vnd[0]), fmt_vnd(r.cost_vnd[1])],
        "minutes": r.minutes,
        "days": r.days,
        "flags": r.flags,
        "checks": [
            {
                "name": c.name,
                "severity": c.severity,
                "measured": c.measured,
                "threshold": c.threshold,
                "reason": c.reason,
            }
            for c in r.checks
        ],
        "overall": r.overall,
        "inputs_echo": r.inputs_echo,
        "data_as_of": r.data_as_of,
        "source": r.source,
        "history_source": r.history_source,
        "integrity": integ,
        "result_hash": r.result_hash,
        "config_hash": r.config_hash,
    }


def format_non_pass_checks(checks: list[LimitCheck]) -> str:
    parts: list[str] = []
    for c in checks:
        if c.severity == "PASS":
            continue
        parts.append(f"{c.name}={c.severity} measured={c.measured} threshold={c.threshold}")
    return "; ".join(parts)
