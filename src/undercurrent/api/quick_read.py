"""Deterministic quick-read templates (vi/en) for F009 — no LLM.

Every number is taken from the supplied payload; caveats when warmup / STALE /
DEGRADED apply. Numbers are wrapped in ⟨…⟩ for mono rendering on the client;
class names are translated (never raw STEALTH_* codes).

Structured fields: conclusion_*, evidence_*, caveat_*; legacy vi/en = conclusion + evidence.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, cast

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
    "VISIBLE_DEPTH_UNRELIABLE": "độ sâu sổ hiển thị không đáng tin",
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
    "VISIBLE_DEPTH_UNRELIABLE": "visible book depth unreliable",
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
    """Top classed symbols — conclusion ⊆ evidence ⊆ table (insight layer)."""
    from undercurrent.api.insight import foreign_insight

    return cast(
        dict[str, str],
        dict(foreign_insight(ranking, quality=quality, dq_flags=dq_flags)),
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
        side = str(e.get("side") or det.get("side") or "").upper()
        # ASK moving down / BID moving up = constructive reprice
        if side == "ASK":
            verb_vi, verb_en = "dời xuống", "moved down to"
        elif side == "BID":
            verb_vi, verb_en = "dời lên", "moved up to"
        else:
            verb_vi, verb_en = "dời giá", "repriced to"
        vi = (
            f"{_bold(sym)} {_mono(hhmm)} {verb_vi} {_mono(px_s)}"
            f" ({_mono(_i(moved))} cp)"
        )
        en = (
            f"{_bold(sym)} {_mono(hhmm)} {verb_en} {_mono(px_s)}"
            f" ({_mono(_i(moved))} sh)"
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


def _group_pulls_by_minute(
    pulls: list[Mapping[str, Any]],
) -> list[tuple[str, str, int, float]]:
    """Group PULL events by (symbol, HH:MM) → (sym, hhmm, count, sum_vnd)."""
    from collections import defaultdict

    buckets: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for e in pulls:
        sym = str(e.get("symbol") or "—")
        hhmm = _clock_hhmm(e.get("ts"))
        buckets[(sym, hhmm)].append(e)
    out: list[tuple[str, str, int, float]] = []
    for (sym, hhmm), items in buckets.items():
        out.append((sym, hhmm, len(items), sum(_vnd(x) for x in items)))
    out.sort(key=lambda t: t[3], reverse=True)
    return out


def book_quick_read(
    payload: Mapping[str, Any],
    *,
    quality: str | None = None,
    dq_flags: list[str] | None = None,
) -> dict[str, str]:
    """Day summary via insight layer — no ⟨⟩ glyphs; LIQUIDITY_TRAP lead."""
    from undercurrent.api.insight import book_insight

    day_all = list(payload.get("day_pulls") or [])
    if not day_all and payload.get("whole_day"):
        day_all = list(payload.get("events") or [])
    payload = dict(payload)
    payload["day_pulls"] = day_all
    return cast(
        dict[str, str],
        dict(book_insight(payload, quality=quality, dq_flags=dq_flags)),
    )


def _humanize_warn(code: str) -> tuple[str, str]:
    u = code.upper().replace(" ", "_")
    if u in _WARN_VI:
        return _WARN_VI[u], _WARN_EN[u]
    vi = code.replace("_", " ").lower()
    en = code.replace("_", " ").lower()
    return vi, en


def _fmt_measured_list(v: Any) -> tuple[str, str]:
    """Humanize list/array measured values (e.g. VISIBLE_DEPTH_UNRELIABLE flags)."""
    if not isinstance(v, (list, tuple)):
        return "", ""
    parts_vi: list[str] = []
    parts_en: list[str] = []
    for item in v:
        s = str(item).strip()
        if not s:
            continue
        a, b = _humanize_warn(s)
        parts_vi.append(a)
        parts_en.append(b)
    return "; ".join(parts_vi), "; ".join(parts_en)


def _check_phrase(check: Mapping[str, Any]) -> tuple[str, str]:
    """Translated check name with measured vs threshold — never raw codes alone."""
    name = str(check.get("name") or check.get("code") or check.get("id") or "")
    label_vi, label_en = _humanize_warn(name)
    measured = check.get("measured")
    threshold = check.get("threshold")

    # DATA_QUALITY with flag list → full human sentence
    if name.upper() == "DATA_QUALITY" and isinstance(measured, (list, tuple)):
        m_vi, m_en = _fmt_measured_list(measured)
        thr = str(threshold or "").strip().lower()
        if thr in {"none allowed", "none_allowed", ""}:
            if m_vi:
                return (
                    f"Chất lượng dữ liệu: {m_vi} (không được phép).",
                    f"Data quality: {m_en} (none allowed).",
                )
        t_vi = (
            "không cho phép"
            if thr in {"none allowed", "none_allowed"}
            else str(threshold)
        )
        t_en = str(threshold) if threshold is not None else "—"
        if m_vi:
            return (
                f"Chất lượng dữ liệu: {m_vi} — ngưỡng {t_vi}.",
                f"Data quality: {m_en} — threshold {t_en}.",
            )

    def _fmt(v: Any, *, vi: bool) -> str:
        if v is None:
            return ""
        if isinstance(v, (list, tuple)):
            a, b = _fmt_measured_list(v)
            return a if vi else b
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
        if isinstance(v, str):
            s = v.strip()
            if s.lower() in {"none allowed", "none_allowed"}:
                return "không cho phép" if vi else "none allowed"
            a, b = _humanize_warn(s)
            return a if vi else b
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
    """Gate-led conclusion via insight layer (FORMULAS §C)."""
    from undercurrent.api.insight import pretrade_insight

    return cast(dict[str, str], dict(pretrade_insight(result)))


def order_detail_quick_read(
    tca: Mapping[str, Any] | None,
    pretrade: Mapping[str, Any] | None,
    *,
    order: Mapping[str, Any] | None = None,
    fills: Sequence[Mapping[str, Any]] | None = None,
    peer: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    """Realized IS vs band + refused liquidity via insight layer."""
    from undercurrent.api.insight import order_detail_insight

    tca_d = dict(tca or {})
    order_d = dict(order or {})
    fills_list: list[Mapping[str, Any]] = list(fills or [])
    if tca_d.get("target_qty") is None and order_d.get("qty") is not None:
        tca_d["target_qty"] = order_d.get("qty")
    if tca_d.get("filled_qty") is None and order_d.get("filled_qty") is not None:
        tca_d["filled_qty"] = order_d.get("filled_qty")
    if tca_d.get("rejected_qty") is None:
        rej = (
            tca_d.get("phantom_refused_qty")
            or tca_d.get("refused_at_pull_qty")
            or tca_d.get("refused_qty")
        )
        if rej is not None:
            tca_d["rejected_qty"] = rej
    if tca_d.get("fee_vnd") is None and fills_list:
        try:
            tca_d["fee_vnd"] = sum(float(f.get("fee_vnd") or 0) for f in fills_list)
        except (TypeError, ValueError):
            pass
    return cast(
        dict[str, str],
        dict(
            order_detail_insight(
                tca_d,
                pretrade,
                order=order_d,
                fills=fills_list,
                peer=peer,
            )
        ),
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