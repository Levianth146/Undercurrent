"""Deterministic quick-read templates (vi/en) for F009 — no LLM.

Every number is taken from the supplied payload; caveats when warmup / STALE /
DEGRADED apply. Numbers are wrapped in ⟨…⟩ for mono rendering on the client;
class names are translated (never raw STEALTH_* codes).

Structured fields: conclusion_*, evidence_*, caveat_*; legacy vi/en = conclusion + evidence.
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
_WARN_VI = {
    "ADV_SHARE": "tỷ trọng ADV",
    "LIMIT": "giới hạn",
}
_WARN_EN = {
    "ADV_SHARE": "ADV share",
    "LIMIT": "limit",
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


def _bold(sym: str) -> str:
    return f"**{sym}**"


def _class_label(code: str) -> tuple[str, str]:
    u = (code or "").upper()
    return _CLASS_VI.get(u, code or "—"), _CLASS_EN.get(u, (code or "—").replace("_", " ").lower())


def _join_body(conclusion: str, evidence: str) -> str:
    parts = [p.strip() for p in (conclusion, evidence) if p and p.strip()]
    return " ".join(parts)


def _pack(
    *,
    conclusion_vi: str,
    conclusion_en: str,
    evidence_vi: str = "",
    evidence_en: str = "",
    caveat_vi: str = "",
    caveat_en: str = "",
) -> dict[str, str]:
    return {
        "conclusion_vi": conclusion_vi,
        "conclusion_en": conclusion_en,
        "evidence_vi": evidence_vi,
        "evidence_en": evidence_en,
        "caveat_vi": caveat_vi,
        "caveat_en": caveat_en,
        "vi": _join_body(conclusion_vi, evidence_vi),
        "en": _join_body(conclusion_en, evidence_en),
    }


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
        "vi": "; ".join(parts_vi) + ".",
        "en": "; ".join(parts_en) + ".",
    }


def _s_leg(side: str, val: float) -> tuple[str, str]:
    """Human phrase for S+/S− legs; negligible → no raw 0.00."""
    if abs(val) < 0.05:
        if side == "pos":
            return "mua ròng không đáng kể", "negligible net buying"
        return "bán ròng không đáng kể", "negligible net selling"
    if side == "pos":
        return f"S+ {_mono(_f(val))}", f"S+ {_mono(_f(val))}"
    return f"S− {_mono(_f(val))}", f"S− {_mono(_f(val))}"


def _net_flow(r: Mapping[str, Any]) -> float:
    if r.get("net_foreign") is not None:
        try:
            return float(r["net_foreign"])
        except (TypeError, ValueError):
            pass
    if r.get("signed_s") is not None:
        try:
            return float(r["signed_s"])
        except (TypeError, ValueError):
            pass
    return float(r.get("s_pos") or 0) - float(r.get("s_neg") or 0)


def _top_flow_symbols(
    ranking: list[Mapping[str, Any]], *, sell: bool, limit: int = 2
) -> list[str]:
    scored = [(str(r.get("symbol") or "—"), _net_flow(r)) for r in ranking]
    if sell:
        picks = sorted((s for s in scored if s[1] < -0.05), key=lambda x: x[1])
    else:
        picks = sorted((s for s in scored if s[1] > 0.05), key=lambda x: x[1], reverse=True)
    return [s for s, _ in picks[:limit]]


def foreign_quick_read(
    ranking: list[Mapping[str, Any]],
    *,
    quality: str | None = None,
    dq_flags: list[str] | None = None,
) -> dict[str, str]:
    """Top net foreign sellers/buyers + |zA| evidence vs baseline."""
    if not ranking:
        return _pack(
            conclusion_vi="**Không có xếp hạng dòng ngoại tại slot này.**",
            conclusion_en="**No foreign flow ranking at this slot.**",
        )

    sellers = _top_flow_symbols(ranking, sell=True)
    buyers = _top_flow_symbols(ranking, sell=False)

    parts_vi: list[str] = []
    parts_en: list[str] = []
    if sellers:
        syms_vi = ", ".join(_bold(s) for s in sellers)
        syms_en = ", ".join(_bold(s) for s in sellers)
        parts_vi.append(f"Khối ngoại bán ròng rõ nhất ở {syms_vi}")
        parts_en.append(f"Foreign net selling strongest in {syms_en}")
    if buyers:
        syms_vi = ", ".join(_bold(s) for s in buyers)
        syms_en = ", ".join(_bold(s) for s in buyers)
        parts_vi.append(f"mua mạnh ở {syms_vi}")
        parts_en.append(f"strong buying in {syms_en}")
    if not parts_vi:
        parts_vi.append("Không có phân hạng dòng ngoại rõ ở slot này")
        parts_en.append("No clear foreign flow ranking at this slot")
    elif len(parts_vi) == 2:
        conclusion_vi = f"**{parts_vi[0]}; {parts_vi[1]}.**"
        conclusion_en = f"**{parts_en[0]}; {parts_en[1]}.**"
    else:
        conclusion_vi = f"**{parts_vi[0]}.**"
        conclusion_en = f"**{parts_en[0]}.**"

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
    pos_vi, pos_en = _s_leg("pos", s_pos)
    neg_vi, neg_en = _s_leg("neg", s_neg)
    n_alerts = sum(1 for r in ranking if r.get("open_alerts"))

    evidence_vi = (
        f"{_bold(sym)} |zA| {_mono(_f(z))} ({cls_vi}; {pos_vi}, {neg_vi}). "
        f"Có {_mono(str(n_alerts))} mã đang mở cảnh báo trong xếp hạng."
    )
    evidence_en = (
        f"{_bold(sym)} |zA| {_mono(_f(z))} ({cls_en}; {pos_en}, {neg_en}). "
        f"{_mono(str(n_alerts))} symbols carry open alerts in the ranking."
    )

    return _pack(
        conclusion_vi=conclusion_vi,
        conclusion_en=conclusion_en,
        evidence_vi=evidence_vi,
        evidence_en=evidence_en,
        caveat_vi=cav["vi"],
        caveat_en=cav["en"],
    )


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
    if "T" in s:
        try:
            from datetime import datetime

            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            from zoneinfo import ZoneInfo

            local = dt.astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
            return local.strftime("%H:%M")
        except (TypeError, ValueError):
            pass
    m = __import__("re").search(r"(\d{2}:\d{2})", s)
    return m.group(1) if m else "—"


def _vnd_billions(v: float) -> tuple[str, str]:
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
    raw_det = e.get("details")
    wall: dict[str, Any] = raw_det if isinstance(raw_det, dict) else {}
    wall_q = wall.get("wall_qty_t0")
    wall_s = f" wall {_mono(_i(wall_q))}" if wall_q is not None else ""
    vi = f"{_bold(sym)} {_mono(hhmm)} rút {_mono(_i(qty))} cp ({_mono(vi_b)}){wall_s}"
    en = f"{_bold(sym)} {_mono(hhmm)} pulled {_mono(_i(qty))} sh ({_mono(en_b)}){wall_s}"
    return vi, en


def _pull_side_phrase(day_pulls: list[Mapping[str, Any]]) -> tuple[str, str]:
    sides = [str(e.get("side") or "").upper() for e in day_pulls if e.get("side")]
    if sides and all(s == "ASK" for s in sides):
        return "đều ở phía bán", "all on the ask (sell) side"
    if sides and all(s == "BID" for s in sides):
        return "đều ở phía mua", "all on the bid side"
    return "", ""


def book_quick_read(
    payload: Mapping[str, Any],
    *,
    quality: str | None = None,
    dq_flags: list[str] | None = None,
) -> dict[str, str]:
    """Day summary conclusion + pull evidence; STALE only in caveat."""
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

    if day_n <= 0 and not day_pulls:
        conclusion_vi = "**Không có rút lệnh lớn trong phiên.**"
        conclusion_en = "**No large order pulls this session.**"
    else:
        side_vi, side_en = _pull_side_phrase(day_pulls)
        if side_vi:
            conclusion_vi = f"**{_mono(str(day_n))} lần rút lệnh lớn trong phiên, {side_vi}.**"
            conclusion_en = f"**{_mono(str(day_n))} large order pulls this session, {side_en}.**"
        else:
            conclusion_vi = f"**{_mono(str(day_n))} lần rút lệnh lớn trong phiên.**"
            conclusion_en = f"**{_mono(str(day_n))} large order pulls this session.**"

    ev_parts_vi: list[str] = []
    ev_parts_en: list[str] = []
    if day_pulls:
        ranked = sorted(day_pulls, key=_vnd, reverse=True)[:3]
        for e in ranked:
            a, b = _pull_phrase(e)
            ev_parts_vi.append(a)
            ev_parts_en.append(b)
    ev_parts_vi.append(
        f"STALE_BOOK {_mono(_i(stale_n))} ({_mono(_f(stale_pct, 1))}% mã trong universe)."
    )
    ev_parts_en.append(
        f"STALE_BOOK {_mono(_i(stale_n))} ({_mono(_f(stale_pct, 1))}% of universe symbols)."
    )

    if not payload.get("whole_day"):
        if not slot_pulls:
            ev_parts_vi.append(f"Slot {_mono(at or '—')}: không có PULL trong cửa sổ.")
            ev_parts_en.append(f"Slot {_mono(at or '—')}: no PULL in window.")
        else:
            top = max(slot_pulls, key=_vnd)
            a, b = _pull_phrase(top)
            ev_parts_vi.append(
                f"Slot {_mono(at or '—')}: {_mono(str(len(slot_pulls)))} PULL, lớn nhất {a}."
            )
            ev_parts_en.append(
                f"Slot {_mono(at or '—')}: {_mono(str(len(slot_pulls)))} PULL, largest {b}."
            )

    evidence_vi = " ".join(ev_parts_vi)
    evidence_en = " ".join(ev_parts_en)

    return _pack(
        conclusion_vi=conclusion_vi,
        conclusion_en=conclusion_en,
        evidence_vi=evidence_vi,
        evidence_en=evidence_en,
        caveat_vi=cav["vi"],
        caveat_en=cav["en"],
    )


def _humanize_warn(code: str) -> tuple[str, str]:
    u = code.upper().replace(" ", "_")
    if u in _WARN_VI:
        return _WARN_VI[u], _WARN_EN[u]
    vi = code.replace("_", " ").lower()
    en = code.replace("_", " ").lower()
    return vi, en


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
    warn_codes = [
        str(c.get("name") or c.get("code") or c.get("id") or "")
        for c in checks
        if str(c.get("severity") or c.get("status") or "").upper() in {"WARN", "REJECT"}
    ]
    warn_codes = [w for w in warn_codes if w]

    conclusion_vi = (
        f"**Lệnh chiếm {_mono(pct_disp)}% sổ hiển thị; cổng tổng thể {_mono(overall)}.**"
    )
    conclusion_en = (
        f"**Order is {_mono(pct_disp)}% of visible book; overall gate {_mono(overall)}.**"
    )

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
    evidence_vi = f"Phần còn lại dự kiến khớp trong {time_vi}."
    evidence_en = f"Remainder expected to fill in {time_en}."

    cav_vi = cav_en = ""
    if warn_codes:
        labels_vi = [_humanize_warn(w)[0] for w in warn_codes]
        labels_en = [_humanize_warn(w)[1] for w in warn_codes]
        cav_vi = "; ".join(labels_vi) + "."
        cav_en = "; ".join(labels_en) + "."

    return _pack(
        conclusion_vi=conclusion_vi,
        conclusion_en=conclusion_en,
        evidence_vi=evidence_vi,
        evidence_en=evidence_en,
        caveat_vi=cav_vi,
        caveat_en=cav_en,
    )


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
        conclusion_vi = "**Chưa có TCA thực hiện.**"
        conclusion_en = "**No realized TCA yet.**"
        evidence_vi = evidence_en = ""
    elif lo is None or hi is None or (lo == 0 and hi == 0):
        conclusion_vi = (
            f"**Chi phí thực hiện {_mono(_f(is_bps))} bps — "
            "chưa gắn dải forecast pretrade.**"
        )
        conclusion_en = (
            f"**Realized cost {_mono(_f(is_bps))} bps — no attached pretrade forecast band.**"
        )
        evidence_vi, evidence_en = _order_fill_evidence(tca)
    else:
        inside = lo <= float(is_bps) <= hi
        if inside:
            conclusion_vi = (
                f"**Chi phí thực hiện {_mono(_f(is_bps))} bps — trong dải dự báo "
                f"{_mono(_f(lo))}–{_mono(_f(hi))} bps.**"
            )
            conclusion_en = (
                f"**Realized cost {_mono(_f(is_bps))} bps — inside forecast band "
                f"{_mono(_f(lo))}–{_mono(_f(hi))} bps.**"
            )
        else:
            conclusion_vi = (
                f"**Chi phí thực hiện {_mono(_f(is_bps))} bps — ngoài dải dự báo "
                f"{_mono(_f(lo))}–{_mono(_f(hi))} bps.**"
            )
            conclusion_en = (
                f"**Realized cost {_mono(_f(is_bps))} bps — outside forecast band "
                f"{_mono(_f(lo))}–{_mono(_f(hi))} bps.**"
            )
            cav_vi = "IS ngoài dải dự báo."
            cav_en = "IS outside forecast band."
        evidence_vi, evidence_en = _order_fill_evidence(tca)

    if has_note:
        cav_vi = (cav_vi + " " + note_vi).strip()
        cav_en = (cav_en + " " + note_en).strip()

    return _pack(
        conclusion_vi=conclusion_vi,
        conclusion_en=conclusion_en,
        evidence_vi=evidence_vi,
        evidence_en=evidence_en,
        caveat_vi=cav_vi,
        caveat_en=cav_en,
    )


def _order_fill_evidence(tca: Mapping[str, Any]) -> tuple[str, str]:
    """Fill stats line when present on TCA."""
    parts_vi: list[str] = []
    parts_en: list[str] = []
    filled = tca.get("filled_qty")
    target = tca.get("target_qty")
    if filled is not None or target is not None:
        parts_vi.append(f"Khớp {_mono(_i(filled))}/{_mono(_i(target))} cp")
        parts_en.append(f"Filled {_mono(_i(filled))}/{_mono(_i(target))} sh")
    dur = tca.get("duration_min")
    if dur is not None:
        parts_vi.append(f"thời gian {_mono(_f(dur, 0))} phút")
        parts_en.append(f"duration {_mono(_f(dur, 0))} min")
    fee = tca.get("fee_vnd")
    if fee is not None:
        parts_vi.append(f"phí {_mono(_i(fee))} VND")
        parts_en.append(f"fees {_mono(_i(fee))} VND")
    rej_q = tca.get("rejected_qty")
    rej_p = tca.get("rejected_pct")
    if rej_q is not None:
        seg_vi = f"từ chối {_mono(_i(rej_q))} cp"
        seg_en = f"rejected {_mono(_i(rej_q))} sh"
        if rej_p is not None:
            seg_vi += f" ({_mono(_f(rej_p, 1))}%)"
            seg_en += f" ({_mono(_f(rej_p, 1))}%)"
        parts_vi.append(seg_vi)
        parts_en.append(seg_en)
    if not parts_vi:
        return "", ""
    return " ".join(parts_vi) + ".", " ".join(parts_en) + "."