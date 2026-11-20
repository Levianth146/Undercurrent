"""Deterministic quick-read templates (vi/en) for F009 — no LLM.

Every number is taken from the supplied payload; caveats when warmup / STALE /
DEGRADED apply. Numbers are wrapped in ⟨…⟩ for mono rendering on the client;
class names are translated (never raw STEALTH_* codes).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

# Markers for UI: ⟨n⟩ → mono; caveat returned separately (amber only there).
_CLASS_VI = {
    "STEALTH_ACCUMULATION": "Tích lũy âm thầm",
    "STEALTH_DISTRIBUTION": "Phân phối âm thầm",
    "AGGRESSIVE_ACCUMULATION": "Tích lũy mạnh",
    "AGGRESSIVE_DISTRIBUTION": "Phân phối mạnh",
    "NEUTRAL": "Trung tính",
}
_CLASS_EN = {
    "STEALTH_ACCUMULATION": "stealth accumulation",
    "STEALTH_DISTRIBUTION": "stealth distribution",
    "AGGRESSIVE_ACCUMULATION": "aggressive accumulation",
    "AGGRESSIVE_DISTRIBUTION": "aggressive distribution",
    "NEUTRAL": "neutral",
}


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


def _mono(s: str) -> str:
    return f"⟨{s}⟩"


def _class_label(code: str) -> tuple[str, str]:
    u = (code or "").upper()
    return _CLASS_VI.get(u, code or "—"), _CLASS_EN.get(u, (code or "—").replace("_", " ").lower())


def _caveat(quality: str | None, flags: list[str] | None, warmup: bool) -> dict[str, str]:
    parts_vi: list[str] = []
    parts_en: list[str] = []
    q = (quality or "").upper()
    fl = [str(x).upper() for x in (flags or [])]
    if warmup or "WARMUP" in fl or any("WARMUP" in x for x in fl):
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
        "vi": "Lưu ý: " + "; ".join(parts_vi) + ".",
        "en": "Note: " + "; ".join(parts_en) + ".",
    }


def _s_leg(side: str, val: float) -> tuple[str, str]:
    """Human phrase for S+/S− legs; negligible → no raw 0.00."""
    if abs(val) < 0.05:
        if side == "pos":
            return "mua ròng không đáng kể", "negligible net buying"
        return "bán ròng không đáng kể", "negligible net selling"
    if side == "pos":
        return f"S+={_mono(_f(val))}", f"S+={_mono(_f(val))}"
    return f"S−={_mono(_f(val))}", f"S−={_mono(_f(val))}"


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
            "caveat_vi": "",
            "caveat_en": "",
        }
    by_abs = sorted(
        ranking,
        key=lambda r: abs(float(r.get("abs_z") or r.get("z_a") or 0)),
        reverse=True,
    )
    top = by_abs[0]
    sym = str(top.get("symbol") or "—")
    cls = str(top.get("class") or "—")
    cls_vi, cls_en = _class_label(cls)
    z = abs(float(top.get("abs_z") or top.get("z_a") or 0))
    s_pos = float(top.get("s_pos") or 0)
    s_neg = float(top.get("s_neg") or 0)
    warmup = bool(top.get("warmup"))
    cav = _caveat(quality, dq_flags or top.get("quality_flags"), warmup)
    accum = "STEALTH_ACCUMULATION" in cls.upper() or "ACCUMULATION" in cls.upper() or s_pos >= s_neg
    pos_vi, pos_en = _s_leg("pos", s_pos)
    neg_vi, neg_en = _s_leg("neg", s_neg)
    if accum:
        vi = (
            f"Đỉnh tích lũy: {sym} ({cls_vi}), |zA|={_mono(_f(z))}, "
            f"{pos_vi}; {neg_vi} so với baseline phiên trước."
        )
        en = (
            f"Top accumulation: {sym} ({cls_en}), |zA|={_mono(_f(z))}, "
            f"{pos_en}; {neg_en} vs prior-session baseline."
        )
    else:
        vi = (
            f"Đỉnh phân phối: {sym} ({cls_vi}), |zA|={_mono(_f(z))}, "
            f"{neg_vi}; {pos_vi} so với baseline phiên trước."
        )
        en = (
            f"Top distribution: {sym} ({cls_en}), |zA|={_mono(_f(z))}, "
            f"{neg_en}; {pos_en} vs prior-session baseline."
        )
    n_alerts = sum(1 for r in ranking if r.get("open_alerts"))
    vi2 = f" Có {_mono(str(n_alerts))} mã đang mở cảnh báo trong xếp hạng."
    en2 = f" {_mono(str(n_alerts))} symbols carry open alerts in the ranking."
    return {
        "vi": vi + vi2,
        "en": en + en2,
        "caveat_vi": cav["vi"],
        "caveat_en": cav["en"],
    }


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


def _pull_qty(e: Mapping[str, Any]) -> int:
    raw = e.get("details")
    det: dict[str, Any] = raw if isinstance(raw, dict) else {}
    for k in ("net_cancel", "wall_qty_t0"):
        if det.get(k) is not None:
            try:
                return int(det[k])
            except (TypeError, ValueError):
                pass
    try:
        return int(e.get("qty") or 0)
    except (TypeError, ValueError):
        return 0


def _clock_hhmm(ts: Any) -> str:
    s = str(ts or "")
    # Prefer +07 wall clock HH:MM
    if "T" in s:
        try:
            from datetime import datetime

            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            # display Asia/Ho_Chi_Minh
            from zoneinfo import ZoneInfo

            local = dt.astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
            return local.strftime("%H:%M")
        except (TypeError, ValueError):
            pass
    m = __import__("re").search(r"(\d{2}:\d{2})", s)
    return m.group(1) if m else "—"


def _vnd_billions(v: float) -> tuple[str, str]:
    """~4,5 tỷ / ~4.5 bn VND."""
    b = v / 1e9
    vi = f"~{_f(b, 1).replace('.', ',')} tỷ"
    en = f"~{_f(b, 1)} bn VND"
    return vi, en


def _pull_phrase(e: Mapping[str, Any]) -> tuple[str, str]:
    sym = str(e.get("symbol") or "—")
    hhmm = _clock_hhmm(e.get("ts"))
    qty = _pull_qty(e)
    vnd = _vnd(e)
    vi_b, en_b = _vnd_billions(vnd)
    vi = f"{sym} {_mono(hhmm)} rút {_mono(_i(qty))} cp ({_mono(vi_b)})"
    en = f"{sym} {_mono(hhmm)} pulled {_mono(_i(qty))} sh ({_mono(en_b)})"
    return vi, en


def book_quick_read(
    payload: Mapping[str, Any],
    *,
    quality: str | None = None,
    dq_flags: list[str] | None = None,
) -> dict[str, str]:
    """Day summary first, then slot line. STALE_BOOK share of symbols."""
    events = list(payload.get("events") or [])
    slot_pulls = [e for e in events if str(e.get("kind") or "").upper() == "PULL"]
    day_pulls = list(payload.get("day_pulls") or [])
    if not day_pulls and payload.get("whole_day"):
        day_pulls = slot_pulls
    day_n = int(payload.get("day_pull_count") or len(day_pulls) or 0)
    if day_n == 0 and day_pulls:
        day_n = len(day_pulls)

    stale_n = int(payload.get("STALE_BOOK_totals") or 0)
    stale_syms = payload.get("STALE_BOOK_symbols")
    universe_n = int(payload.get("universe_n") or 0) or 30
    if stale_syms is not None:
        try:
            stale_pct = 100.0 * float(stale_syms) / max(universe_n, 1)
        except (TypeError, ValueError):
            stale_pct = 0.0
    else:
        ranking = list(payload.get("ranking") or [])
        n_sym = max(len(ranking), 1)
        stale_pct = 100.0 * stale_n / n_sym if ranking else 0.0

    at = str(payload.get("at") or "")
    cav = _caveat(quality, dq_flags, False)

    # --- day line ---
    if day_n <= 0 and not day_pulls:
        day_vi = (
            f"Trong phiên: không có PULL; STALE_BOOK {_mono(_i(stale_n))} "
            f"({_mono(_f(stale_pct, 1))}% mã)."
        )
        day_en = (
            f"Session: no PULL; STALE_BOOK {_mono(_i(stale_n))} "
            f"({_mono(_f(stale_pct, 1))}% of symbols)."
        )
    else:
        ranked = sorted(day_pulls, key=_vnd, reverse=True)[:3]
        if not ranked and day_n > 0:
            phrases_vi = phrases_en = ""
        else:
            parts_vi, parts_en = [], []
            for e in ranked:
                a, b = _pull_phrase(e)
                parts_vi.append(a)
                parts_en.append(b)
            phrases_vi = " — " + ", ".join(parts_vi) if parts_vi else ""
            phrases_en = " — " + ", ".join(parts_en) if parts_en else ""
        day_vi = (
            f"Trong phiên: {_mono(str(day_n))} PULL{phrases_vi}; "
            f"STALE_BOOK {_mono(_i(stale_n))} ({_mono(_f(stale_pct, 1))}% mã)."
        )
        day_en = (
            f"Session: {_mono(str(day_n))} PULL{phrases_en}; "
            f"STALE_BOOK {_mono(_i(stale_n))} ({_mono(_f(stale_pct, 1))}% of symbols)."
        )

    # --- slot line ---
    if payload.get("whole_day"):
        slot_vi = slot_en = ""
    elif not slot_pulls:
        slot_vi = f" Slot {_mono(at or '—')}: không có PULL trong cửa sổ."
        slot_en = f" Slot {_mono(at or '—')}: no PULL in window."
    else:
        top = max(slot_pulls, key=_vnd)
        a, b = _pull_phrase(top)
        slot_vi = (
            f" Slot {_mono(at or '—')}: {_mono(str(len(slot_pulls)))} PULL, lớn nhất {a}."
        )
        slot_en = (
            f" Slot {_mono(at or '—')}: {_mono(str(len(slot_pulls)))} PULL, largest {b}."
        )

    return {
        "vi": day_vi + slot_vi,
        "en": day_en + slot_en,
        "caveat_vi": cav["vi"],
        "caveat_en": cav["en"],
    }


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
        str(c.get("name") or c.get("code") or c.get("id") or "")
        for c in checks
        if str(c.get("severity") or c.get("status") or "").upper() in {"WARN", "REJECT"}
    ]
    warn_s = ", ".join(w.replace("_", " ") for w in warns if w) or "—"
    time_vi = (
        f"~{_mono(_f(minutes, 0))} phút"
        if minutes is not None
        else (f"~{_mono(_f(days, 1))} ngày" if days is not None else "—")
    )
    time_en = (
        f"~{_mono(_f(minutes, 0))} min"
        if minutes is not None
        else (f"~{_mono(_f(days, 1))} days" if days is not None else "—")
    )
    has_warn = bool(warns)
    vi = (
        f"Lệnh chiếm {_mono(pct_disp)}% sổ hiển thị; phần còn lại dự kiến khớp trong {time_vi}; "
        f"cổng {_mono(overall)}."
    )
    en = (
        f"Order is {_mono(pct_disp)}% of visible book; remainder expected in {time_en}; "
        f"gate {_mono(overall)}."
    )
    cav_vi = f"Cảnh báo: {warn_s}." if has_warn else ""
    cav_en = f"Warnings: {warn_s}." if has_warn else ""
    return {"vi": vi, "en": en, "caveat_vi": cav_vi, "caveat_en": cav_en}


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
    # Prefer localized open-loop copy (never paste English TCA note into vi).
    note_vi = (
        "Mô phỏng open-loop: IS thực hiện thiếu tác động vĩnh viễn nên thường "
        "thấp hơn dự báo căn bậc hai; chỉ có phản hồi qua việc tiêu hao sổ ảo."
    )
    note_en = (
        "Open-loop simulation: realized IS lacks permanent impact so it is usually "
        "below the square-root forecast; the only feedback is virtual-book depletion."
    )
    has_note = bool(tca.get("open_loop_bias_note"))
    cav_vi = cav_en = ""
    if is_bps is None:
        vi = "Chưa có TCA thực hiện."
        en = "No realized TCA yet."
    elif lo is None or hi is None or (lo == 0 and hi == 0):
        vi = f"IS thực hiện {_mono(_f(is_bps))} bps; chưa gắn dải forecast pretrade."
        en = f"Realized IS {_mono(_f(is_bps))} bps; no attached pretrade forecast band."
    else:
        inside = lo <= float(is_bps) <= hi
        where_vi = "trong" if inside else "ngoài"
        where_en = "inside" if inside else "outside"
        vi = (
            f"IS thực hiện {_mono(_f(is_bps))} bps, {where_vi} dải dự báo "
            f"[{_mono(_f(lo))}, {_mono(_f(hi))}] bps."
        )
        en = (
            f"Realized IS {_mono(_f(is_bps))} bps, {where_en} forecast band "
            f"[{_mono(_f(lo))}, {_mono(_f(hi))}] bps."
        )
        if not inside:
            cav_vi = "IS ngoài dải dự báo."
            cav_en = "IS outside forecast band."
    if has_note:
        cav_vi = (cav_vi + " " + note_vi).strip()
        cav_en = (cav_en + " " + note_en).strip()
    return {"vi": vi, "en": en, "caveat_vi": cav_vi, "caveat_en": cav_en}
