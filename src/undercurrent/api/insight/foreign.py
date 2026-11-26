"""Foreign quick-read — rank by labelled-side CUSUM strength (not §A11 tier)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from undercurrent.api.insight.direction import class_direction, labelled_cusum
from undercurrent.api.insight.pack import InsightPack, bold, f_num, f_ty, pack

_CLASS_VI = {
    "STEALTH_ACCUMULATION": "Tích lũy âm thầm",
    "STEALTH_DISTRIBUTION": "Phân phối âm thầm",
    "AGGRESSIVE_ACCUMULATION": "Tích lũy mạnh",
    "AGGRESSIVE_DISTRIBUTION": "Phân phối mạnh",
    "ACCUMULATION": "Tích lũy",
    "DISTRIBUTION": "Phân phối",
    "NEUTRAL": "Trung tính",
    "MIXED": "Tín hiệu hai chiều",
}
_CLASS_EN = {
    "STEALTH_ACCUMULATION": "stealth accumulation",
    "STEALTH_DISTRIBUTION": "stealth distribution",
    "AGGRESSIVE_ACCUMULATION": "aggressive accumulation",
    "AGGRESSIVE_DISTRIBUTION": "aggressive distribution",
    "ACCUMULATION": "accumulation",
    "DISTRIBUTION": "distribution",
    "NEUTRAL": "neutral",
    "MIXED": "two-sided signal",
}


def class_label_vi(cls: str, *, absorption: bool = False) -> str:
    base = _CLASS_VI.get(cls, cls)
    if not absorption:
        return base
    if "ACCUM" in cls.upper():
        return "Tích lũy · giá ngược chiều (hấp thụ)"
    if "DIST" in cls.upper():
        return "Phân phối · giá ngược chiều (đỡ giá)"
    return base


def _effective_class(r: Mapping[str, Any]) -> str:
    """Class from row, else open classification alert (GAS consistency)."""
    c = str(r.get("class") or "").strip()
    if c and c not in {"—", "-", "None", "null", "NEUTRAL"}:
        return c
    for a in r.get("open_alerts") or []:
        if not isinstance(a, Mapping):
            continue
        at = str(a.get("alert_type") or a.get("class") or "")
        if class_direction(at) != "neutral":
            return at
    return ""


def _has_class(r: Mapping[str, Any]) -> bool:
    return class_direction(_effective_class(r)) != "neutral"


def _session_vnd(r: Mapping[str, Any]) -> float | None:
    for k in ("nfv_vnd", "session_nfv_vnd", "nfv_d"):
        if r.get(k) is not None:
            try:
                return float(r[k])
            except (TypeError, ValueError):
                pass
    for a in r.get("open_alerts") or []:
        if not isinstance(a, Mapping):
            continue
        raw_ex = a.get("explanation")
        ex: Mapping[str, Any] = raw_ex if isinstance(raw_ex, Mapping) else {}
        for k in ("window_dnfv_vnd", "run_dnfv_vnd"):
            if ex.get(k) is not None:
                try:
                    return float(ex[k])
                except (TypeError, ValueError):
                    pass
    return None


def _top_by_cusum(
    ranking: list[Mapping[str, Any]], *, buy: bool, limit: int = 2
) -> list[Mapping[str, Any]]:
    scored: list[tuple[float, Mapping[str, Any]]] = []
    for r in ranking:
        cls = _effective_class(r)
        d = class_direction(cls)
        if buy and d != "buy":
            continue
        if not buy and d != "sell":
            continue
        sp = float(r.get("s_pos") or 0)
        sn = float(r.get("s_neg") or 0)
        scored.append((labelled_cusum(cls, sp, sn), {**dict(r), "class": cls}))
    scored.sort(key=lambda t: t[0], reverse=True)
    return [r for _, r in scored[:limit]]


def _fmt_named(rows: list[Mapping[str, Any]], *, buy: bool, vi: bool) -> str:
    parts: list[str] = []
    for r in rows:
        sym = bold(str(r.get("symbol")))
        sp = float(r.get("s_pos") or 0)
        sn = float(r.get("s_neg") or 0)
        cls = _effective_class(r)
        s = labelled_cusum(cls, sp, sn)
        if buy:
            lab = f"S+ {f_num(s, 1, vi=vi)}"
        else:
            lab = f"S− {f_num(s, 1, vi=vi)}"
        parts.append(f"{sym} ({lab})")
    return ", ".join(parts)


def foreign_insight(
    ranking: list[Mapping[str, Any]],
    *,
    quality: str | None = None,
    dq_flags: list[str] | None = None,
) -> InsightPack:
    """Conclusion: strongest CUSUM by side + session VND in evidence."""
    if not ranking:
        return pack(
            conclusion_vi="Không có xếp hạng dòng ngoại tại slot này.",
            conclusion_en="No foreign flow ranking at this slot.",
        )

    sellers = _top_by_cusum(ranking, buy=False)
    buyers = _top_by_cusum(ranking, buy=True)
    named = sellers + buyers

    if not named:
        return pack(
            conclusion_vi="Không có mã mang lớp tín hiệu tại slot này.",
            conclusion_en="No classed symbols at this slot.",
        )

    parts_vi: list[str] = []
    parts_en: list[str] = []
    if sellers:
        parts_vi.append(
            "Tín hiệu phân phối mạnh nhất: " + _fmt_named(sellers, buy=False, vi=True)
        )
        parts_en.append(
            "Strongest distribution signals: " + _fmt_named(sellers, buy=False, vi=False)
        )
    if buyers:
        parts_vi.append("tích lũy: " + _fmt_named(buyers, buy=True, vi=True))
        parts_en.append("accumulation: " + _fmt_named(buyers, buy=True, vi=False))

    conclusion_vi = "; ".join(parts_vi) + "."
    conclusion_en = "; ".join(parts_en) + "."

    ev_vi: list[str] = []
    ev_en: list[str] = []
    seen: set[str] = set()
    for r in named:
        sym = str(r.get("symbol") or "—")
        if sym in seen:
            continue
        seen.add(sym)
        cls = _effective_class(r)
        cls_vi = _CLASS_VI.get(cls.upper(), cls)
        cls_en = _CLASS_EN.get(cls.upper(), cls.replace("_", " ").lower())
        vnd = _session_vnd(r)
        label_dir = class_direction(cls)
        if vnd is None:
            # No bare bán/mua without VND — CUSUM only
            ev_vi.append(f"{bold(sym)} {cls_vi}")
            ev_en.append(f"{bold(sym)} {cls_en}")
            continue
        # Session net vs class label disagree → baseline-relative CUSUM note
        if label_dir == "buy" and vnd < 0:
            ev_vi.append(
                f"{bold(sym)} {cls_vi} — lực bán giảm so với nhịp thường "
                f"(phiên vẫn bán ròng {f_ty(abs(vnd), vi=True)})"
            )
            ev_en.append(
                f"{bold(sym)} {cls_en} — selling eased vs own baseline "
                f"(session still net sold {f_ty(abs(vnd), vi=False)})"
            )
        elif label_dir == "sell" and vnd > 0:
            ev_vi.append(
                f"{bold(sym)} {cls_vi} — lực mua giảm so với nhịp thường "
                f"(phiên vẫn mua ròng {f_ty(abs(vnd), vi=True)})"
            )
            ev_en.append(
                f"{bold(sym)} {cls_en} — buying eased vs own baseline "
                f"(session still net bought {f_ty(abs(vnd), vi=False)})"
            )
        elif vnd < 0:
            ev_vi.append(f"{bold(sym)} bán ròng {f_ty(abs(vnd), vi=True)} ({cls_vi})")
            ev_en.append(f"{bold(sym)} net sold {f_ty(abs(vnd), vi=False)} ({cls_en})")
        elif vnd > 0:
            ev_vi.append(f"{bold(sym)} mua ròng {f_ty(abs(vnd), vi=True)} ({cls_vi})")
            ev_en.append(f"{bold(sym)} net bought {f_ty(abs(vnd), vi=False)} ({cls_en})")
        else:
            ev_vi.append(f"{bold(sym)} {cls_vi}")
            ev_en.append(f"{bold(sym)} {cls_en}")

    cav_parts_vi: list[str] = []
    cav_parts_en: list[str] = []
    q = (quality or "").upper()
    fl = [str(x).upper() for x in (dq_flags or [])]
    if any(bool(r.get("warmup")) for r in ranking):
        cav_parts_vi.append("đang khởi động")
        cav_parts_en.append("warming up")
    if q == "DEGRADED" or "DEGRADED" in fl:
        cav_parts_vi.append("chất lượng suy giảm")
        cav_parts_en.append("degraded quality")
    if q == "STALE" or "STALE" in fl:
        cav_parts_vi.append("dữ liệu cũ")
        cav_parts_en.append("stale")

    return pack(
        conclusion_vi=conclusion_vi,
        conclusion_en=conclusion_en,
        evidence_vi="; ".join(ev_vi) + ("." if ev_vi else ""),
        evidence_en="; ".join(ev_en) + ("." if ev_en else ""),
        caveat_vi="; ".join(cav_parts_vi),
        caveat_en="; ".join(cav_parts_en),
    )
