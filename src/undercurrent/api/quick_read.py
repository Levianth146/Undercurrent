"""Deterministic quick-read templates (vi/en) for F009 — no LLM.

Every number is taken from the supplied payload; caveats when warmup / STALE /
DEGRADED apply. Numbers are wrapped in ⟨…⟩ for mono rendering on the client;
class names are translated (never raw STEALTH_* codes).

Structured fields: conclusion_*, evidence_*, caveat_*; legacy vi/en = conclusion + evidence.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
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
    "ORDER_NOTIONAL_MAX": "vượt trần giá trị lệnh",
    "PARTICIPATION_ADV": "vượt tỷ lệ ADV",
    "POST_TRADE_WEIGHT": "tỷ trọng sau giao dịch",
    "POST_TRADE_HHI": "HHI sau giao dịch",
    "POST_TRADE_TOP3": "top-3 sau giao dịch",
    "LIQUIDITY_DAYS": "ngày thanh khoản",
    "BAND": "vượt dải giá",
    "LOT": "lô không hợp lệ",
    "CASH": "thiếu tiền mặt",
    "SELLABLE": "thiếu KL bán được",
    "DATA_QUALITY": "chất lượng dữ liệu",
    "RESTRICTED": "mã hạn chế",
}
_WARN_EN = {
    "ADV_SHARE": "ADV share",
    "LIMIT": "limit",
    "ORDER_NOTIONAL_MAX": "order notional above cap",
    "PARTICIPATION_ADV": "ADV participation",
    "POST_TRADE_WEIGHT": "post-trade weight",
    "POST_TRADE_HHI": "post-trade HHI",
    "POST_TRADE_TOP3": "post-trade top-3",
    "LIQUIDITY_DAYS": "liquidity days",
    "BAND": "band breach",
    "LOT": "invalid lot",
    "CASH": "insufficient cash",
    "SELLABLE": "insufficient sellable qty",
    "DATA_QUALITY": "data quality",
    "RESTRICTED": "restricted symbol",
}


def _f(n: Any, digits: int = 2, *, vi: bool = False) -> str:
    """Fixed decimals; vi=True → decimal comma (14,01)."""
    try:
        s = f"{float(n):.{digits}f}"
    except (TypeError, ValueError):
        return "—"
    return s.replace(".", ",") if vi else s


def _i(n: Any) -> str:
    """Integer with vi thousands dots (40.300)."""
    try:
        return f"{int(n):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "—"


def _compact_vnd(n: Any, *, vi: bool = True) -> str:
    """15,0 tr / 15.0M style for fee / notional."""
    try:
        v = abs(float(n))
    except (TypeError, ValueError):
        return "—"
    sign = "-" if float(n) < 0 else ""
    if v >= 1e9:
        body = _f(v / 1e9, 1, vi=vi)
        return f"{sign}{body} {'tỷ' if vi else 'bn'}"
    if v >= 1e6:
        body = _f(v / 1e6, 1, vi=vi)
        return f"{sign}{body} {'tr' if vi else 'M'}"
    return f"{sign}{_i(int(round(v)))}" if vi else f"{sign}{int(round(v)):,}"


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


def _pull_qty(e: Mapping[str, Any]) -> int:
    """Pulled net shares — FORMULAS §B8 net_cancel; never wall_qty_t0."""
    raw = e.get("details")
    det: dict[str, Any] = raw if isinstance(raw, dict) else {}
    for k in ("pulled_net", "net_cancel", "net_cancelled_qty"):
        if det.get(k) is not None:
            try:
                return int(det[k])
            except (TypeError, ValueError):
                pass
    # Top-level qty on PULL rows is often wall size — only use if no details
    if not det:
        try:
            return int(e.get("qty") or 0)
        except (TypeError, ValueError):
            return 0
    return 0


def _vnd(e: Mapping[str, Any]) -> float:
    """Pulled notional = pulled_net × price (not wall × price / qty_vnd)."""
    qty = _pull_qty(e)
    try:
        px = float(e.get("price") or 0)
    except (TypeError, ValueError):
        px = 0.0
    if qty and px:
        return float(qty) * px
    raw = e.get("details")
    det: dict[str, Any] = raw if isinstance(raw, dict) else {}
    for k in ("pulled_vnd", "net_cancelled_vnd"):
        if det.get(k) is not None:
            try:
                return float(det[k])
            except (TypeError, ValueError):
                pass
    return 0.0


def _clock_hhmm(ts: Any) -> str:
    """HH:MM in Asia/Ho_Chi_Minh — never leave UTC clock as-is."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    hcm = ZoneInfo("Asia/Ho_Chi_Minh")
    if isinstance(ts, datetime):
        # Naive wire clocks are UTC (same as ISO strings without offset).
        dt = ts if ts.tzinfo is not None else ts.replace(tzinfo=ZoneInfo("UTC"))
        return dt.astimezone(hcm).strftime("%H:%M")
    s = str(ts or "").strip()
    if not s:
        return "—"
    # ISO with T or space; Z → +00:00
    cand = s.replace("Z", "+00:00")
    if " " in cand and "T" not in cand[:20]:
        # "2026-11-20 07:28:08+00:00" from str(datetime)
        cand = cand.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(cand)
        if dt.tzinfo is None:
            # Naive: treat as UTC if looks like exchange wire, else HCM
            dt = dt.replace(tzinfo=ZoneInfo("UTC"))
        return dt.astimezone(hcm).strftime("%H:%M")
    except (TypeError, ValueError):
        pass
    m = __import__("re").search(r"(\d{2}:\d{2})", s)
    return m.group(1) if m else "—"


def _vnd_billions(v: float) -> tuple[str, str]:
    b = v / 1e9
    vi = f"~{_f(b, 2, vi=True)} tỷ"
    en = f"~{_f(b, 2)} bn VND"
    return vi, en


def _pull_phrase(e: Mapping[str, Any]) -> tuple[str, str]:
    """FORMULAS §B8 — PULL / REPRICE phrasing for quick-read."""
    sym = str(e.get("symbol") or "—")
    hhmm = _clock_hhmm(e.get("ts"))
    kind = str(e.get("kind") or "PULL").upper()
    raw = e.get("details")
    det: dict[str, Any] = raw if isinstance(raw, dict) else {}
    at_touch = bool(det.get("at_touch") or e.get("at_touch"))
    if kind == "REPRICE":
        moved = int(det.get("moved_qty") or _pull_qty(e) or 0)
        new_px = det.get("new_price") or e.get("new_price")
        try:
            px_s = _i(int(float(new_px))) if new_px is not None else "—"
        except (TypeError, ValueError):
            px_s = "—"
        vi = (
            f"{_bold(sym)} {_mono(hhmm)} dời giá tích cực {_mono(_i(moved))} cp"
            f" → {_mono(px_s)}"
        )
        en = (
            f"{_bold(sym)} {_mono(hhmm)} reprice {_mono(_i(moved))} sh"
            f" → {_mono(px_s)}"
        )
        return vi, en
    qty = _pull_qty(e)
    vnd = _vnd(e)
    vi_b, en_b = _vnd_billions(vnd)
    if at_touch:
        verb_vi, verb_en = "rút lệnh tại giá tốt nhất", "pulled at touch"
    else:
        verb_vi, verb_en = "rút lệnh (bẫy thanh khoản)", "pulled (liquidity trap)"
    vi = f"{_bold(sym)} {_mono(hhmm)} {verb_vi} {_mono(_i(qty))} cp ({_mono(vi_b)})"
    en = f"{_bold(sym)} {_mono(hhmm)} {verb_en} {_mono(_i(qty))} sh ({_mono(en_b)})"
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


def _check_phrase(check: Mapping[str, Any]) -> tuple[str, str]:
    """Translated check name with measured vs threshold — never raw codes alone."""
    name = str(check.get("name") or check.get("code") or check.get("id") or "")
    label_vi, label_en = _humanize_warn(name)
    measured = check.get("measured")
    threshold = check.get("threshold")

    def _fmt(v: Any, *, vi: bool) -> str:
        if v is None:
            return ""
        if isinstance(v, Mapping):
            # warn/reject pair — prefer warn for display
            w = v.get("warn")
            r = v.get("reject")
            if w is not None and r is not None:
                try:
                    wf, rf = float(w), float(r)
                    if abs(wf) <= 1.5 and abs(rf) <= 1.5:
                        return (
                            f"{_f(wf * 100, 1, vi=vi)}%/{_f(rf * 100, 1, vi=vi)}%"
                            if vi
                            else f"{wf * 100:.1f}%/{rf * 100:.1f}%"
                        )
                    if abs(wf) >= 1e9:
                        return f"{_compact_vnd(wf, vi=vi)}/{_compact_vnd(rf, vi=vi)}"
                except (TypeError, ValueError):
                    pass
            return str(w if w is not None else r)
        try:
            f = float(v)
        except (TypeError, ValueError):
            return str(v)
        if abs(f) <= 1.5 and name.upper().startswith("POST_TRADE"):
            return f"{_f(f * 100, 1, vi=vi)}%" if vi else f"{f * 100:.1f}%"
        if abs(f) >= 1e9:
            return _compact_vnd(f, vi=vi)
        return _f(f, 1, vi=vi) if vi else f"{f:.1f}"

    m_vi, m_en = _fmt(measured, vi=True), _fmt(measured, vi=False)
    t_vi, t_en = _fmt(threshold, vi=True), _fmt(threshold, vi=False)
    if m_vi and t_vi:
        vi = f"{label_vi} {_mono(m_vi)} > {_mono(t_vi)}"
        en = f"{label_en} {_mono(m_en)} > {_mono(t_en)}"
        return vi, en
    if m_vi:
        return f"{label_vi} {_mono(m_vi)}", f"{label_en} {_mono(m_en)}"
    return label_vi, label_en


def pretrade_quick_read(result: Mapping[str, Any]) -> dict[str, str]:
    """Visible book share, minutes, warnings."""
    pct = result.get("pct_vis")
    try:
        pct_disp = (
            _f(float(pct) * 100, 1, vi=True)
            if pct is not None and float(pct) <= 1
            else _f(pct, 1, vi=True)
        )
        pct_disp_en = (
            f"{float(pct) * 100:.1f}" if pct is not None and float(pct) <= 1 else _f(pct, 1)
        )
    except (TypeError, ValueError):
        pct_disp = pct_disp_en = "—"
    minutes = result.get("minutes")
    days = result.get("days")
    overall = str(result.get("overall") or "—")
    checks = result.get("checks") or []
    warn_checks = [
        c
        for c in checks
        if isinstance(c, Mapping)
        and str(c.get("severity") or c.get("status") or "").upper() in {"WARN", "REJECT"}
    ]

    conclusion_vi = (
        f"**Lệnh chiếm {_mono(pct_disp)}% sổ hiển thị; cổng tổng thể {_mono(overall)}.**"
    )
    conclusion_en = (
        f"**Order is {_mono(pct_disp_en)}% of visible book; overall gate {_mono(overall)}.**"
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
    if warn_checks:
        phrases = [_check_phrase(c) for c in warn_checks]
        cav_vi = "; ".join(p[0] for p in phrases) + "."
        cav_en = "; ".join(p[1] for p in phrases) + "."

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
    *,
    order: Mapping[str, Any] | None = None,
    fills: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, str]:
    """Realized IS vs forecast band + fill evidence + open-loop note."""
    tca = dict(tca or {})
    pretrade = pretrade or {}
    order = order or {}
    fills_list: list[Mapping[str, Any]] = list(fills or [])

    # Enrich TCA from order / fills when fields missing
    if tca.get("target_qty") is None and order.get("qty") is not None:
        tca["target_qty"] = order.get("qty")
    if tca.get("filled_qty") is None and order.get("filled_qty") is not None:
        tca["filled_qty"] = order.get("filled_qty")
    if tca.get("rejected_qty") is None:
        rej = (
            tca.get("phantom_refused_qty")
            or tca.get("refused_at_pull_qty")
            or tca.get("refused_qty")
        )
        if rej is not None:
            tca["rejected_qty"] = rej
    if tca.get("fee_vnd") is None and fills_list:
        try:
            tca["fee_vnd"] = sum(float(f.get("fee_vnd") or 0) for f in fills_list)
        except (TypeError, ValueError):
            pass
    if tca.get("duration_min") is None and len(fills_list) >= 2:
        try:
            from datetime import datetime

            ts = sorted(
                datetime.fromisoformat(str(f["ts"]).replace("Z", "+00:00"))
                for f in fills_list
                if f.get("ts")
            )
            if len(ts) >= 2:
                tca["duration_min"] = (ts[-1] - ts[0]).total_seconds() / 60.0
        except (TypeError, ValueError):
            pass
    if tca.get("rejected_pct") is None and tca.get("rejected_qty") is not None:
        filled = float(tca.get("filled_qty") or 0)
        rej = float(tca["rejected_qty"])
        denom = filled + rej
        if denom > 0:
            tca["rejected_pct"] = 100.0 * rej / denom

    is_bps = tca.get("IS_bps") if tca.get("IS_bps") is not None else tca.get("is_bps")
    band = pretrade.get("impact_bps") or tca.get("forecast_impact_bps")
    lo = hi = None
    if isinstance(band, (list, tuple)) and len(band) >= 2:
        try:
            lo, hi = float(band[0]), float(band[1])
        except (TypeError, ValueError):
            lo = hi = None
    if lo == 0 and hi == 0:
        lo = hi = None

    note_vi = (
        "mô phỏng open-loop không có tác động vĩnh viễn nên kết quả thường lạc quan."
    )
    note_en = (
        "open-loop simulation has no permanent impact so results are usually optimistic."
    )
    has_note = bool(tca.get("open_loop_bias_note"))
    cav_vi = cav_en = ""

    if is_bps is None:
        conclusion_vi = "**Chưa có TCA thực hiện.**"
        conclusion_en = "**No realized TCA yet.**"
        evidence_vi = evidence_en = ""
    elif lo is None or hi is None:
        conclusion_vi = (
            f"**Chi phí thực hiện {_bold(_f(is_bps, vi=True))} bps — "
            "chưa gắn dải forecast pretrade.**"
        )
        conclusion_en = (
            f"**Realized cost {_bold(_f(is_bps))} bps — no attached pretrade forecast band.**"
        )
        evidence_vi, evidence_en = _order_fill_evidence(tca)
    else:
        val = float(is_bps)
        band_vi = f"{_f(lo, vi=True)}–{_f(hi, vi=True)}"
        band_en = f"{_f(lo)}–{_f(hi)}"
        if lo <= val <= hi:
            rel_vi, rel_en = "trong", "inside"
        elif val < lo:
            rel_vi, rel_en = "thấp hơn", "below"
        else:
            rel_vi, rel_en = "cao hơn", "above"
        conclusion_vi = (
            f"**Chi phí thực hiện {_bold(_f(is_bps, vi=True))} bps — "
            f"{rel_vi} dải dự báo {_bold(band_vi)} bps.**"
        )
        conclusion_en = (
            f"**Realized cost {_bold(_f(is_bps))} bps — "
            f"{rel_en} forecast band {_bold(band_en)} bps.**"
        )
        if rel_vi != "trong":
            cav_vi = f"IS {rel_vi} dải dự báo."
            cav_en = f"IS {rel_en} forecast band."
        evidence_vi, evidence_en = _order_fill_evidence(tca)

    if has_note:
        # Prefer open-loop caveat; drop the short outside-band line when note present
        cav_vi = note_vi
        cav_en = note_en

    return _pack(
        conclusion_vi=conclusion_vi,
        conclusion_en=conclusion_en,
        evidence_vi=evidence_vi,
        evidence_en=evidence_en,
        caveat_vi=cav_vi,
        caveat_en=cav_en,
    )


def _order_fill_evidence(tca: Mapping[str, Any]) -> tuple[str, str]:
    """Fill stats: khớp qty, duration, fee compact, refused share."""
    filled = tca.get("filled_qty")
    target = tca.get("target_qty")
    if target is None and filled is not None:
        target = filled
    rej_q = tca.get("rejected_qty")
    if rej_q is None:
        rej_q = tca.get("phantom_refused_qty")
    rej_p = tca.get("rejected_pct")
    if rej_p is None and rej_q is not None and filled is not None:
        denom = float(filled) + float(rej_q)
        if denom > 0:
            rej_p = 100.0 * float(rej_q) / denom

    if filled is None and target is None and rej_q is None:
        return "", ""

    fv = _i(filled) if filled is not None else "—"
    tv = _i(target) if target is not None else "—"
    vi = f"Khớp {_bold(f'{fv}/{tv}')} cổ"
    if filled is not None and target is not None:
        en = f"Filled {_bold(f'{int(filled):,}/{int(target):,}')} sh"
    else:
        en = f"Filled {_bold(f'{fv}/{tv}')} sh"

    dur = tca.get("duration_min")
    if dur is not None:
        d_vi = _f(dur, 0, vi=True)
        d_en = _f(dur, 0)
        vi += f" trong {_bold(d_vi)} phút"
        en += f" in {_bold(d_en)} min"

    fee = tca.get("fee_vnd")
    if fee is not None:
        vi += f", phí {_bold(_compact_vnd(fee, vi=True))}"
        en += f", fees {_bold(_compact_vnd(fee, vi=False))}"

    if rej_q is not None:
        seg_vi = f"{_bold(_i(rej_q))} cổ"
        seg_en = f"{_bold(f'{int(rej_q):,}')} sh"
        if rej_p is not None:
            seg_vi += f" ({_bold(_f(rej_p, 1, vi=True))}%)"
            seg_en += f" ({_bold(_f(rej_p, 1))}%)"
        vi += f"; {seg_vi} bị từ chối"
        en += f"; {seg_en} refused due to cancelled book liquidity"

    return vi + ".", en + "."