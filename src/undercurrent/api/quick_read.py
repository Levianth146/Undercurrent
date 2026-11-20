"""Deterministic quick-read templates (vi/en) for F009 — no LLM.

Every number is taken from the supplied payload; caveats when warmup / STALE /
DEGRADED apply.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _f(n: Any, digits: int = 2) -> str:
    try:
        return f"{float(n):.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def _i(n: Any) -> str:
    try:
        return f"{int(n):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "—"


def _caveat(quality: str | None, flags: list[str] | None, warmup: bool) -> dict[str, str]:
    parts_vi: list[str] = []
    parts_en: list[str] = []
    q = (quality or "").upper()
    fl = [str(x).upper() for x in (flags or [])]
    if warmup or "WARMUP" in fl:
        parts_vi.append("đang warmup — ngưỡng chưa ổn định")
        parts_en.append("warmup — thresholds not yet stable")
    if q == "STALE" or "STALE" in fl:
        parts_vi.append("dữ liệu STALE")
        parts_en.append("data is STALE")
    if q == "DEGRADED" or "DEGRADED" in fl:
        parts_vi.append("chất lượng DEGRADED")
        parts_en.append("quality is DEGRADED")
    if not parts_vi:
        return {"vi": "", "en": ""}
    return {
        "vi": " Lưu ý: " + "; ".join(parts_vi) + ".",
        "en": " Note: " + "; ".join(parts_en) + ".",
    }


def foreign_quick_read(
    ranking: list[Mapping[str, Any]],
    *,
    quality: str | None = None,
    dq_flags: list[str] | None = None,
) -> dict[str, str]:
    """Top accumulation / distribution vs baseline."""
    if not ranking:
        return {
            "vi": "Không có xếp hạng dòng ngoại tại slot này.",
            "en": "No foreign ranking at this slot.",
        }
    by_abs = sorted(
        ranking,
        key=lambda r: abs(float(r.get("abs_z") or r.get("z_a") or 0)),
        reverse=True,
    )
    top = by_abs[0]
    sym = str(top.get("symbol") or "—")
    cls = str(top.get("class") or "—")
    z = abs(float(top.get("abs_z") or top.get("z_a") or 0))
    s_pos = float(top.get("s_pos") or 0)
    s_neg = float(top.get("s_neg") or 0)
    warmup = bool(top.get("warmup"))
    cav = _caveat(quality, dq_flags or top.get("quality_flags"), warmup)
    accum = "STEALTH_ACCUMULATION" in cls.upper() or s_pos >= s_neg
    if accum:
        vi = (
            f"Đỉnh tích lũy: {sym} (class {cls}), |zA|={_f(z)}, "
            f"S+={_f(s_pos)} / S−={_f(s_neg)} so với baseline phiên trước."
        )
        en = (
            f"Top accumulation: {sym} (class {cls}), |zA|={_f(z)}, "
            f"S+={_f(s_pos)} / S−={_f(s_neg)} vs prior-session baseline."
        )
    else:
        vi = (
            f"Đỉnh phân phối: {sym} (class {cls}), |zA|={_f(z)}, "
            f"S−={_f(s_neg)} / S+={_f(s_pos)} so với baseline phiên trước."
        )
        en = (
            f"Top distribution: {sym} (class {cls}), |zA|={_f(z)}, "
            f"S−={_f(s_neg)} / S+={_f(s_pos)} vs prior-session baseline."
        )
    n_alerts = sum(1 for r in ranking if r.get("open_alerts"))
    vi2 = f" Có {n_alerts} mã đang mở alert trong ranking."
    en2 = f" {n_alerts} symbols carry open alerts in the ranking."
    return {"vi": vi + vi2 + cav["vi"], "en": en + en2 + cav["en"]}


def book_quick_read(
    payload: Mapping[str, Any],
    *,
    quality: str | None = None,
    dq_flags: list[str] | None = None,
) -> dict[str, str]:
    """Pulls today with wall / pulled VND / STALE_BOOK share."""
    events = list(payload.get("events") or [])
    pulls = [e for e in events if str(e.get("kind") or "").upper() == "PULL"]
    stale_n = int(payload.get("STALE_BOOK_totals") or 0)
    ranking = list(payload.get("ranking") or [])
    n_sym = max(len(ranking), 1)
    stale_pct = 100.0 * stale_n / n_sym if ranking else 0.0
    if not pulls:
        vi = f"Không có PULL trong cửa sổ. STALE_BOOK={_i(stale_n)} ({_f(stale_pct, 1)}% mã)."
        en = f"No PULL in window. STALE_BOOK={_i(stale_n)} ({_f(stale_pct, 1)}% of symbols)."
        cav = _caveat(quality, dq_flags, False)
        return {"vi": vi + cav["vi"], "en": en + cav["en"]}
    # Largest pull by qty_vnd / wall
    def _vnd(e: Mapping[str, Any]) -> float:
        raw = e.get("details")
        det: dict[str, Any] = raw if isinstance(raw, dict) else {}
        if det.get("qty_vnd") is not None:
            try:
                return float(det["qty_vnd"])
            except (TypeError, ValueError):
                pass
        try:
            return float(e.get("price") or 0) * float(e.get("qty") or 0)
        except (TypeError, ValueError):
            return 0.0

    top = max(pulls, key=_vnd)
    raw_det = top.get("details")
    det: dict[str, Any] = raw_det if isinstance(raw_det, dict) else {}
    wall = det.get("wall_qty_t0") or top.get("qty")
    nc = det.get("net_cancel")
    ts = str(top.get("ts") or "")[-8:]
    vi = (
        f"{_i(len(pulls))} PULL hôm nay; lớn nhất {top.get('symbol')} "
        f"wall={_i(wall)} net_cancel={_i(nc)} lúc {ts}; "
        f"kéo ~{_i(int(_vnd(top)))} VND. STALE_BOOK={_i(stale_n)} ({_f(stale_pct, 1)}%)."
    )
    en = (
        f"{_i(len(pulls))} PULLs today; largest {top.get('symbol')} "
        f"wall={_i(wall)} net_cancel={_i(nc)} at {ts}; "
        f"~{_i(int(_vnd(top)))} VND pulled. STALE_BOOK={_i(stale_n)} ({_f(stale_pct, 1)}%)."
    )
    cav = _caveat(quality, dq_flags, False)
    return {"vi": vi + cav["vi"], "en": en + cav["en"]}


def pretrade_quick_read(result: Mapping[str, Any]) -> dict[str, str]:
    """Visible book share, minutes, warnings."""
    pct = result.get("pct_vis")
    try:
        pct_disp = f"{float(pct) * 100:.1f}" if pct is not None and float(pct) <= 1 else _f(pct, 1)
    except (TypeError, ValueError):
        pct_disp = "—"
    minutes = result.get("minutes")
    days = result.get("days")
    overall = str(result.get("overall") or "—")
    checks = result.get("checks") or []
    warns = [
        str(c.get("code") or c.get("id") or "")
        for c in checks
        if str(c.get("severity") or c.get("status") or "").upper() in {"WARN", "REJECT"}
    ]
    warn_s = ", ".join(w for w in warns if w) or "—"
    time_vi = (
        f"~{_f(minutes, 0)} phút"
        if minutes is not None
        else (f"~{_f(days, 1)} ngày" if days is not None else "—")
    )
    time_en = (
        f"~{_f(minutes, 0)} min"
        if minutes is not None
        else (f"~{_f(days, 1)} days" if days is not None else "—")
    )
    vi = (
        f"Lệnh chiếm {pct_disp}% sổ hiển thị; phần còn lại dự kiến khớp trong {time_vi}; "
        f"cổng {overall}; cảnh báo: {warn_s}."
    )
    en = (
        f"Order is {pct_disp}% of visible book; remainder expected in {time_en}; "
        f"gate {overall}; warnings: {warn_s}."
    )
    return {"vi": vi, "en": en}


def order_detail_quick_read(
    tca: Mapping[str, Any] | None,
    pretrade: Mapping[str, Any] | None,
) -> dict[str, str]:
    """Realized IS vs forecast band + open-loop note."""
    tca = tca or {}
    pretrade = pretrade or {}
    is_bps = tca.get("IS_bps") if tca.get("IS_bps") is not None else tca.get("is_bps")
    band = pretrade.get("impact_bps") or tca.get("forecast_impact_bps")
    lo = hi = None
    if isinstance(band, (list, tuple)) and len(band) >= 2:
        try:
            lo, hi = float(band[0]), float(band[1])
        except (TypeError, ValueError):
            lo = hi = None
    note = str(tca.get("open_loop_bias_note") or "")
    if is_bps is None:
        vi = "Chưa có TCA thực hiện."
        en = "No realized TCA yet."
    elif lo is None or hi is None or (lo == 0 and hi == 0):
        vi = f"IS thực hiện {_f(is_bps)} bps; chưa gắn dải forecast pretrade."
        en = f"Realized IS {_f(is_bps)} bps; no attached pretrade forecast band."
    else:
        inside = lo <= float(is_bps) <= hi
        where_vi = "trong" if inside else "ngoài"
        where_en = "inside" if inside else "outside"
        vi = (
            f"IS thực hiện {_f(is_bps)} bps, {where_vi} dải dự báo "
            f"[{_f(lo)}, {_f(hi)}] bps."
        )
        en = (
            f"Realized IS {_f(is_bps)} bps, {where_en} forecast band "
            f"[{_f(lo)}, {_f(hi)}] bps."
        )
    if note:
        vi += " " + note
        en += " " + note
    return {"vi": vi, "en": en}
