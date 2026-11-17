"""Batch pretrade report — reports/pretrade/YYYY-MM-DD-HHMM-<side>-<notional>.md+.json."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from undercurrent.execution.format_out import fmt_bps, fmt_price, fmt_vnd
from undercurrent.execution.pretrade import LimitCheck, PretradeResult

DISCLAIMER = "Công cụ phân tích học thuật, không phải khuyến nghị đầu tư."
_OVERALL_RANK = {"REJECT": 0, "WARN": 1, "PASS": 2}

COST_VIS_COL = "Chi phí nếu quét ngay (bps, sổ lệnh 3 bước)"
IMPACT_COL = "Impact nếu chia theo lịch ρ (bps)"
FOOTNOTE = (
    f"**Chú thích cột chi phí:** `{COST_VIS_COL}` = `cost_vis_bps` "
    f"(walk 3 mức sổ lệnh ngay). `{IMPACT_COL}` = khoảng "
    f"`impact_bps` [κ=0.5, κ=1.0] khi chia lệnh theo lịch tham gia ρ. "
    "Với cổ phiếu giá thấp, `cost_vis_bps` có thể **lớn hơn** impact lịch vì "
    "bước giá (tick) tính theo bps = tick/price lớn hơn (cùng tick 100 VND "
    "là ~10 bps ở 10.000 VND nhưng chỉ ~0.4 bps ở 250.000 VND)."
)

_VND_CHECKS = frozenset({"ORDER_NOTIONAL_MAX", "CASH"})
_RATIO_CHECKS = frozenset(
    {
        "PARTICIPATION_ADV",
        "POST_TRADE_WEIGHT",
        "POST_TRADE_HHI",
        "POST_TRADE_TOP3",
    }
)
_DAYS_CHECKS = frozenset({"LIQUIDITY_DAYS"})


def _ty(x: Any) -> str:
    """VND → 'N.NN tỷ'."""
    d = Decimal(str(x))
    return f"{float(d / Decimal('1000000000')):.2f} tỷ"


def _pct2(x: Any) -> str:
    return f"{float(x) * 100.0:.2f} %"


def _fmt_measured(name: str, measured: Any) -> str:
    if measured is None:
        return "—"
    if name in _VND_CHECKS:
        try:
            return _ty(measured)
        except Exception:  # noqa: BLE001
            return str(measured)
    if name in _RATIO_CHECKS:
        try:
            return _pct2(measured)
        except Exception:  # noqa: BLE001
            return str(measured)
    if name in _DAYS_CHECKS:
        try:
            return f"{float(measured):.2f} ngày"
        except Exception:  # noqa: BLE001
            return str(measured)
    if name == "DATA_QUALITY":
        return str(measured)
    return str(measured)


def _fmt_threshold(name: str, threshold: Any) -> str:
    if threshold is None:
        return "—"
    if isinstance(threshold, dict) and "warn" in threshold and "reject" in threshold:
        w, r = threshold["warn"], threshold["reject"]
        if name in _VND_CHECKS:
            return f"warn {_ty(w)} / reject {_ty(r)}"
        if name in _RATIO_CHECKS:
            return f"warn {_pct2(w)} / reject {_pct2(r)}"
        if name in _DAYS_CHECKS:
            return f"warn {float(w):.2f} ngày / reject {float(r):.2f} ngày"
        return f"warn {w} / reject {r}"
    return str(threshold)


def _participation_frac(checks: list[LimitCheck]) -> float | None:
    for c in checks:
        if c.name == "PARTICIPATION_ADV" and c.measured is not None:
            try:
                return float(c.measured)
            except (TypeError, ValueError):
                return None
    return None


def _non_pass_cells(checks: list[LimitCheck]) -> list[str]:
    """``name=measured vs threshold`` with rounded display units."""
    out: list[str] = []
    for c in checks:
        if c.severity == "PASS":
            continue
        out.append(
            f"{c.name}={_fmt_measured(c.name, c.measured)} vs "
            f"{_fmt_threshold(c.name, c.threshold)}"
        )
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
    pct_vis_pct = (
        round(float(result.pct_vis) * 100.0, 2) if result.pct_vis is not None else None
    )
    integ = result.integrity or {}
    return {
        "symbol": str(result.inputs_echo.get("symbol") or ""),
        "adv20_vnd_bn": round(adv_bn, 2) if adv_bn is not None else None,
        "participation_pct": round(part * 100.0, 2) if part is not None else None,
        "Q": result.Q,
        "pct_vis_pct": pct_vis_pct,
        "VWAP_vis": fmt_price(result.VWAP_vis),
        "cost_vis_bps": fmt_bps(result.cost_vis_bps),
        "impact_bps": [fmt_bps(result.impact_bps[0]), fmt_bps(result.impact_bps[1])],
        "cost_vnd": [fmt_vnd(result.cost_vnd[0]), fmt_vnd(result.cost_vnd[1])],
        "minutes": result.minutes,
        "days": result.days,
        "book_age_s": integ.get("book_age_s"),
        "p99_gap_s": integ.get("p99_gap_s"),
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
        "cost_vis_column": COST_VIS_COL,
        "impact_column": IMPACT_COL,
        "footnote": FOOTNOTE,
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
            f"| Mã | ADV20 (tỷ) | Tham gia % | Q | % hiển thị | VWAP_vis | "
            f"{COST_VIS_COL} | {IMPACT_COL} | Chi phí VND [lo, hi] | "
            f"Tuổi sổ (s) | p99 gap (s) | Phút|Ngày | Overall | Checks không PASS |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in payload.get("rows") or []:
        adv = r.get("adv20_vnd_bn")
        adv_s = f"{adv:.2f}" if adv is not None else "—"
        part = r.get("participation_pct")
        part_s = f"{part:.2f}" if part is not None else "—"
        pct = r.get("pct_vis_pct")
        pct_s = f"{pct:.2f} %" if pct is not None else "—"
        vwap = r.get("VWAP_vis") if r.get("VWAP_vis") is not None else "—"
        cv = r.get("cost_vis_bps")
        cv_s = f"{cv:.2f}" if cv is not None else "—"
        ib = r.get("impact_bps") or [None, None]
        ib_s = f"[{ib[0]}, {ib[1]}]"
        cost = r.get("cost_vnd") or [None, None]
        cost_s = f"[{cost[0]}, {cost[1]}]"
        age = r.get("book_age_s")
        age_s = f"{float(age):.1f}" if age is not None else "—"
        p99 = r.get("p99_gap_s")
        p99_s = f"{float(p99):.1f}" if p99 is not None else "—"
        checks = "; ".join(r.get("non_pass_checks") or []) or "—"
        lines.append(
            f"| {r.get('symbol')} | {adv_s} | {part_s} | {r.get('Q')} | {pct_s} | "
            f"{vwap} | {cv_s} | {ib_s} | {cost_s} | {age_s} | {p99_s} | "
            f"{_dur_cell(r)} | {r.get('overall')} | {checks} |"
        )
    lines.extend(["", FOOTNOTE, ""])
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
    "COST_VIS_COL",
    "DISCLAIMER",
    "FOOTNOTE",
    "IMPACT_COL",
    "build_payload",
    "render_markdown",
    "report_stem",
    "row_from_result",
    "sort_rows",
    "write_report",
]
