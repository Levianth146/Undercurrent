"""Pretrade quick-read — warn/reject thresholds as short bullet lines."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from undercurrent.api.insight.pack import InsightPack, f_int, f_num, f_ty, pack

_WARN_VI = {
    "ORDER_NOTIONAL_MAX": "giá trị lệnh",
    "PARTICIPATION_ADV": "tỷ lệ ADV",
    "POST_TRADE_WEIGHT": "tỷ trọng sau lệnh",
    "POST_TRADE_HHI": "HHI sau lệnh",
    "POST_TRADE_TOP3": "top-3 sau lệnh",
    "DATA_QUALITY": "chất lượng dữ liệu",
    "VISIBLE_DEPTH_UNRELIABLE": "độ sâu sổ không đáng tin",
    "CASH": "thiếu tiền mặt",
    "SELLABLE": "thiếu KL bán được",
    "BAND": "dải giá",
    "LOT": "lô",
    "RESTRICTED": "mã hạn chế",
    "LIQUIDITY_DAYS": "ngày thanh khoản",
}
_WARN_EN = {k: k.replace("_", " ").lower() for k in _WARN_VI}
_WARN_EN.update(
    {
        "ORDER_NOTIONAL_MAX": "order notional",
        "POST_TRADE_WEIGHT": "post-trade weight",
        "DATA_QUALITY": "data quality",
        "VISIBLE_DEPTH_UNRELIABLE": "visible depth unreliable",
    }
)


def _pct_check(name: str) -> bool:
    return name.upper().startswith("POST_TRADE") or name.upper() == "PARTICIPATION_ADV"


def _as_float(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _thr_pair(threshold: Any) -> tuple[float | None, float | None]:
    if isinstance(threshold, Mapping):
        return _as_float(threshold.get("warn")), _as_float(threshold.get("reject"))
    f = _as_float(threshold)
    return None, f


def _fmt_money_or_pct(name: str, v: float, *, vi: bool) -> str:
    if _pct_check(name) and abs(v) <= 1.5:
        return f"{f_num(v * 100, 1, vi=vi)}%"
    if abs(v) >= 1e9:
        return f_ty(v, vi=vi)
    return f_num(v, 1, vi=vi)


def _notional_bullets(
    measured: Any, threshold: Any, *, vi: bool
) -> list[str]:
    m = _as_float(measured)
    warn, rej = _thr_pair(threshold)
    if m is None:
        return []
    bits: list[str] = []
    if warn is not None and m > warn:
        if vi:
            bits.append(f"> ngưỡng cảnh báo {f_ty(warn, vi=True)}")
        else:
            bits.append(f"> warn {f_ty(warn, vi=False)}")
    if rej is not None:
        if m >= rej:
            bits.append(
                f"≥ trần từ chối {f_ty(rej, vi=True)}"
                if vi
                else f"≥ reject {f_ty(rej, vi=False)}"
            )
        else:
            bits.append(
                f"< trần từ chối {f_ty(rej, vi=True)}"
                if vi
                else f"< reject {f_ty(rej, vi=False)}"
            )
    if not bits:
        return []
    head = f_ty(m, vi=vi)
    return [f"{head} " + "; ".join(bits)]


def _weight_bullet(
    name: str, measured: Any, threshold: Any, severity: str, *, vi: bool
) -> str | None:
    m = _as_float(measured)
    warn, rej = _thr_pair(threshold)
    if m is None:
        return None
    label = _WARN_VI.get(name.upper(), name) if vi else _WARN_EN.get(name.upper(), name)
    # Compare against the breached band
    if severity == "REJECT" and rej is not None:
        thr = rej
        cmp_vi, cmp_en = ">", ">"
    elif warn is not None and m > warn:
        thr = warn
        cmp_vi, cmp_en = ">", ">"
    elif rej is not None:
        thr = rej
        cmp_vi, cmp_en = ">", ">"
    else:
        return None
    if vi:
        return (
            f"{label} {_fmt_money_or_pct(name, m, vi=True)} "
            f"{cmp_vi} {_fmt_money_or_pct(name, thr, vi=True)}"
        )
    return (
        f"{label} {_fmt_money_or_pct(name, m, vi=False)} "
        f"{cmp_en} {_fmt_money_or_pct(name, thr, vi=False)}"
    )


def _check_bullets(checks: list[Mapping[str, Any]]) -> tuple[list[str], list[str]]:
    vi_lines: list[str] = []
    en_lines: list[str] = []
    ranked = sorted(
        [
            c
            for c in checks
            if str(c.get("severity") or c.get("status") or "").upper() in {"WARN", "REJECT"}
        ],
        key=lambda c: (
            0 if "WEIGHT" in str(c.get("name") or "").upper() else 1,
            0 if "NOTIONAL" in str(c.get("name") or "").upper() else 2,
            0 if str(c.get("severity") or "").upper() == "REJECT" else 1,
        ),
    )
    for c in ranked:
        name = str(c.get("name") or c.get("code") or "")
        sev = str(c.get("severity") or c.get("status") or "").upper()
        if name.upper() == "POST_TRADE_HHI" and any(
            "WEIGHT" in str(x.get("name") or "").upper() for x in ranked
        ):
            continue
        # Soft book-trust note yields to the numeric depth-mult bullet below
        if name.upper() == "VISIBLE_DEPTH_UNRELIABLE":
            continue
        if name.upper() == "ORDER_NOTIONAL_MAX":
            vi_lines.extend(_notional_bullets(c.get("measured"), c.get("threshold"), vi=True))
            en_lines.extend(_notional_bullets(c.get("measured"), c.get("threshold"), vi=False))
            continue
        # Skip "none allowed" / text thresholds that produce "> không cho phép"
        thr = c.get("threshold")
        if isinstance(thr, str) and "none" in thr.lower():
            measured = c.get("measured")
            if isinstance(measured, (list, tuple)) and measured:
                # VISIBLE_DEPTH_UNRELIABLE yields to numeric depth-mult bullet
                flags = [
                    str(x)
                    for x in measured
                    if str(x).upper() != "VISIBLE_DEPTH_UNRELIABLE"
                ]
                if not flags:
                    continue
                labels_vi = [
                    _WARN_VI.get(x.upper(), x.replace("_", " ").lower()) for x in flags
                ]
                labels_en = [
                    _WARN_EN.get(x.upper(), x.replace("_", " ").lower()) for x in flags
                ]
                vi_lines.append("; ".join(labels_vi))
                en_lines.append("; ".join(labels_en))
            continue
        b_vi = _weight_bullet(name, c.get("measured"), thr, sev, vi=True)
        b_en = _weight_bullet(name, c.get("measured"), thr, sev, vi=False)
        if b_vi:
            vi_lines.append(b_vi)
        if b_en:
            en_lines.append(b_en)
    return vi_lines, en_lines


_GATE_VI = {"PASS": "Đạt", "WARN": "Cảnh báo", "REJECT": "Từ chối"}


def pretrade_insight(result: Mapping[str, Any]) -> InsightPack:
    overall = str(result.get("overall") or "—").upper()
    overall_vi = _GATE_VI.get(overall, overall)
    checks = [c for c in (result.get("checks") or []) if isinstance(c, Mapping)]
    bullets_vi, bullets_en = _check_bullets(checks)

    Q = result.get("Q")
    Q_vis = result.get("Q_vis")
    minutes = result.get("minutes")
    try:
        q_i = int(Q) if Q is not None else None
        qv_i = int(Q_vis) if Q_vis is not None else None
    except (TypeError, ValueError):
        q_i = qv_i = None

    depth_mult: float | None = None
    if q_i and qv_i and qv_i > 0:
        depth_mult = q_i / qv_i

    lines_vi = [overall_vi, *bullets_vi]
    lines_en = [overall, *bullets_en]

    if depth_mult is not None and depth_mult >= 2:
        rho_s = f_num(result.get("rho") or 0.1, 2, vi=True)
        rho_en = f_num(result.get("rho") or 0.1, 2)
        depth_vi = f"lệnh ≈{f_num(depth_mult, 0, vi=True)}× độ sâu hiển thị"
        depth_en = f"order ≈{f_num(depth_mult, 0)}× visible depth"
        if minutes is not None:
            depth_vi += f", cần ~{f_num(minutes, 0, vi=True)} phút ở ρ {rho_s}"
            depth_en += f", ~{f_num(minutes, 0)} min at ρ {rho_en}"
        lines_vi.append(depth_vi)
        lines_en.append(depth_en)

    # Prefer gate + notional warn/reject; depth fills remaining slot (max 4)
    conclusion_vi = "\n".join(f"• {ln}" for ln in lines_vi[:4])
    conclusion_en = "\n".join(f"• {ln}" for ln in lines_en[:4])

    ev_vi = []
    ev_en = []
    if q_i is not None:
        ev_vi.append(f"KL lệnh {f_int(q_i, vi=True)}")
        ev_en.append(f"Order qty {f_int(q_i, vi=False)}")
    if qv_i is not None:
        ev_vi.append(f"KL sổ {f_int(qv_i, vi=True)}")
        ev_en.append(f"Visible qty {f_int(qv_i, vi=False)}")
    if minutes is not None:
        ev_vi.append(f"~{f_num(minutes, 0, vi=True)} phút")
        ev_en.append(f"~{f_num(minutes, 0)} min")

    return pack(
        conclusion_vi=conclusion_vi,
        conclusion_en=conclusion_en,
        evidence_vi=(" · ".join(ev_vi) + ".") if ev_vi else "",
        evidence_en=(" · ".join(ev_en) + ".") if ev_en else "",
    )
