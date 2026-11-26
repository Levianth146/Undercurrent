"""Shared pack / format helpers — no ⟨⟩ glyphs in user-facing text."""

from __future__ import annotations

from typing import Any, TypedDict


class InsightPack(TypedDict):
    conclusion_vi: str
    conclusion_en: str
    evidence_vi: str
    evidence_en: str
    caveat_vi: str
    caveat_en: str
    vi: str
    en: str


def f_num(n: Any, digits: int = 2, *, vi: bool = False) -> str:
    try:
        s = f"{float(n):.{digits}f}"
    except (TypeError, ValueError):
        return "—"
    return s.replace(".", ",") if vi else s


def f_int(n: Any, *, vi: bool = True) -> str:
    try:
        v = int(n)
    except (TypeError, ValueError):
        return "—"
    if vi:
        return f"{v:,}".replace(",", ".")
    return f"{v:,}"


def f_ty(vnd: Any, *, vi: bool = True) -> str:
    try:
        b = float(vnd) / 1e9
    except (TypeError, ValueError):
        return "—"
    body = f_num(b, 2, vi=vi)
    return f"{body} tỷ" if vi else f"{body} bn VND"


def bold(sym: str) -> str:
    return f"**{sym}**"


def join_body(conclusion: str, evidence: str) -> str:
    parts = [p.strip() for p in (conclusion, evidence) if p and p.strip()]
    return " ".join(parts)


def pack(
    *,
    conclusion_vi: str,
    conclusion_en: str,
    evidence_vi: str = "",
    evidence_en: str = "",
    caveat_vi: str = "",
    caveat_en: str = "",
) -> InsightPack:
    return {
        "conclusion_vi": conclusion_vi,
        "conclusion_en": conclusion_en,
        "evidence_vi": evidence_vi,
        "evidence_en": evidence_en,
        "caveat_vi": caveat_vi,
        "caveat_en": caveat_en,
        "vi": join_body(conclusion_vi, evidence_vi),
        "en": join_body(conclusion_en, evidence_en),
    }
