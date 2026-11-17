"""Batch pretrade report — reports/pretrade/YYYY-MM-DD-HHMM-<side>-<notional>.md+.json."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from undercurrent.execution.format_out import fmt_bps, fmt_pct, fmt_price, fmt_vnd
from undercurrent.execution.pretrade import LimitCheck, PretradeResult

DISCLAIMER = "Công cụ phân tích học thuật, không phải khuyến nghị đầu tư."
_OVERALL_RANK = {"REJECT": 0, "WARN": 1, "PASS": 2}


def _participation_frac(checks: list[LimitCheck]) -> float | None:
    for c in checks:
        if c.name == "PARTICIPATION_ADV" and c.measured is not None:
            try:
                return float(c.measured)
            except (TypeError, ValueError):
                return None
    return None


def _non_pass_cells(checks: list[LimitCheck]) -> list[str]:
    """``name=measured vs threshold`` for every non-PASS check."""
    out: list[str] = []
    for c in checks:
        if c.severity == "PASS":
            continue
        out.append(f"{c.name}={c.measured} vs {c.threshold}")
    return out


def row_from_result(
    result: PretradeResult,
    *,
    adv20_vnd: Decimal | None,
) -> dict[str, Any]:
    """One report row from a §C7 result + ADV20."""
    part = _participation_frac(result.checks)
    adv_bn = None
    if adv20_vnd is not None and adv20_vnd > 0:
        adv_bn = float(adv20_vnd / Decimal("1000000000"))
    return {
        "symbol": str(result.inputs_echo.get("symbol") or ""),
        "adv20_vnd_bn": round(adv_bn, 2) if adv_bn is not None else None,
        "participation_pct": round(part * 100.0, 4) if part is not None else None,
        "Q": result.Q,
        "pct_vis": fmt_pct(result.pct_vis),
        "VWAP_vis": fmt_price(result.VWAP_vis),
        "cost_vis_bps": fmt_bps(result.cost_vis_bps),
        "impact_bps": [fmt_bps(result.impact_bps[0]), fmt_bps(result.impact_bps[1])],
        "cost_vnd": [fmt_vnd(result.cost_vnd[0]), fmt_vnd(result.cost_vnd[1])],
        "minutes": result.minutes,
        "days": result.days,
        "overall": result.overall,
        "non_pass_checks": _non_pass_cells(result.checks),
        "result_hash": result.result_hash,
        "data_as_of": result.data_as_of,
        "config_hash": result.config_hash,
    }


def sort_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """REJECT first, then WARN, then PASS; within band participation % desc."""

    def key(r: dict[str, Any]) -> tuple[Any, ...]:
        sev = _OVERALL_RANK.get(str(r.get("overall") or ""), 9)
        part = r.get("participation_pct")
        # None participation sorts last within severity
        part_missing = 1 if part is None else 0
        part_desc = -float(part) if part is not None else 0.0
        return (sev, part_missing, part_desc, str(r.get("symbol") or ""))

    return sorted(rows, key=key)


def report_stem(
    *,
    session_date: str,
    as_of: datetime | None,
    side: str,
    notional_vnd: Decimal | int | str | None,
) -> str:
    """``YYYY-MM-DD-HHMM-<side>-<notional>``."""
    if as_of is not None:
        local = as_of
        if as_of.tzinfo is not None:
            from zoneinfo import ZoneInfo

            local = as_of.astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
        hhmm = f"{local.hour:02d}{local.minute:02d}"
    else:
        hhmm = "latest"
    side_u = side.upper()
    if notional_vnd is None:
        n_s = "Q"
    else:
        n_s = str(int(Decimal(str(notional_vnd))))
    return f"{session_date}-{hhmm}-{side_u}-{n_s}"


def build_payload(
    rows: list[dict[str, Any]],
    *,
    session_date: str,
    side: str,
    notional_vnd: Decimal | int | str | None,
    as_of: datetime | None,
    data_as_of: str | None,
    config_hash: str | None,
) -> dict[str, Any]:
    sorted_rows = sort_rows(rows)
    return {
        "disclaimer": DISCLAIMER,
        "session_date": session_date,
        "as_of": as_of.isoformat() if as_of is not None else None,
        "data_as_of": data_as_of,
        "side": side.upper(),
        "notional_vnd": (
            str(int(Decimal(str(notional_vnd)))) if notional_vnd is not None else None
        ),
        "config_hash": config_hash,
        "n": len(sorted_rows),
        "rows": sorted_rows,
    }


def _dur_cell(row: dict[str, Any]) -> str:
    if row.get("minutes") is not None:
        return f"{row['minutes']} phút"
    if row.get("days") is not None:
        return f"{float(row['days']):.2f} ngày"
    return "—"


def render_markdown(payload: dict[str, Any]) -> str:
    """Vietnamese batch pretrade table."""
    sd = payload.get("session_date")
    side = payload.get("side")
    notion = payload.get("notional_vnd")
    as_of = payload.get("as_of") or ""
    lines = [
        f"# Ước lượng tác động trước giao dịch — {sd} {side} {notion} VND",
        "",
        DISCLAIMER,
        "",
        f"- **data_as_of**: {payload.get('data_as_of')}",
        f"- **as_of**: {as_of}",
        f"- **config_hash**: `{payload.get('config_hash')}`",
        f"- **n**: {payload.get('n')}",
        "",
        "## Kết quả theo mã",
        "",
        (
            "| Mã | ADV20 (tỷ) | Tham gia % | Q | % hiển thị | VWAP_vis | "
            "Chi phí bps (vis) | Impact bps [lo, hi] | Chi phí VND [lo, hi] | "
            "Phút|Ngày | Overall | Checks không PASS |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in payload.get("rows") or []:
        adv = r.get("adv20_vnd_bn")
        adv_s = f"{adv:.2f}" if adv is not None else "—"
        part = r.get("participation_pct")
        part_s = f"{part:.4f}" if part is not None else "—"
        pct = r.get("pct_vis")
        pct_s = f"{pct:.4f}" if pct is not None else "—"
        vwap = r.get("VWAP_vis") if r.get("VWAP_vis") is not None else "—"
        cv = r.get("cost_vis_bps")
        cv_s = f"{cv:.2f}" if cv is not None else "—"
        ib = r.get("impact_bps") or [None, None]
        ib_s = f"[{ib[0]}, {ib[1]}]"
        cost = r.get("cost_vnd") or [None, None]
        cost_s = f"[{cost[0]}, {cost[1]}]"
        checks = "; ".join(r.get("non_pass_checks") or []) or "—"
        lines.append(
            f"| {r.get('symbol')} | {adv_s} | {part_s} | {r.get('Q')} | {pct_s} | "
            f"{vwap} | {cv_s} | {ib_s} | {cost_s} | {_dur_cell(r)} | "
            f"{r.get('overall')} | {checks} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_report(
    payload: dict[str, Any],
    *,
    out_dir: Path,
    stem: str,
) -> tuple[Path, Path]:
    """Write ``{stem}.md`` and ``{stem}.json`` under out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / f"{stem}.md"
    json_path = out_dir / f"{stem}.json"
    md_path.write_text(render_markdown(payload), encoding="utf-8")
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return md_path, json_path


__all__ = [
    "DISCLAIMER",
    "build_payload",
    "render_markdown",
    "report_stem",
    "row_from_result",
    "sort_rows",
    "write_report",
]
