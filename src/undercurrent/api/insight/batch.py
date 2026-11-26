"""Batch-eval insight conclusion from coverage / bias buckets."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from undercurrent.api.insight.pack import f_num


def bucket_lower_pct(name: str) -> float | None:
    """Lower bound of an ADV bucket name like ``[25%,∞)`` or ``≥25 % ADV``."""
    u = str(name or "").strip()
    if not u:
        return None
    m = re.search(r"[\[≥>=]\s*(\d+(?:[.,]\d+)?)\s*%?", u)
    if not m:
        m = re.search(r"^(\d+(?:[.,]\d+)?)\s*%", u)
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", "."))
    except ValueError:
        return None


def pick_adv25_bucket(
    buckets: Sequence[Mapping[str, Any]],
) -> Mapping[str, Any] | None:
    """First bucket whose lower bound ≥ 25 % ADV (not name containing 'ADV')."""
    best: Mapping[str, Any] | None = None
    best_lo: float | None = None
    for row in buckets:
        name = str(row.get("name") or row.get("bucket") or "")
        lo = bucket_lower_pct(name)
        if lo is None or lo < 25.0 - 1e-9:
            continue
        if best_lo is None or lo < best_lo:
            best = row
            best_lo = lo
    return best


def _fmt_day_vi(iso: str) -> str:
    """2026-11-16 → 16/11."""
    s = str(iso)
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return f"{int(s[8:10])}/{int(s[5:7])}"
    return s


def human_run_label(run: Mapping[str, Any], *, lang: str = "vi") -> str:
    """Human label instead of raw filename stem — no 'seed' in vi."""
    df = run.get("date_from") or (run.get("dates") or [None])[0]
    dt = run.get("date_to") or df
    n = run.get("n_orders") or run.get("n")
    parts: list[str] = []
    if df and dt and str(df) != str(dt):
        if lang == "vi":
            parts.append(f"{_fmt_day_vi(str(df))}–{_fmt_day_vi(str(dt))}")
        else:
            parts.append(f"{df}…{dt}")
    elif df:
        parts.append(_fmt_day_vi(str(df)) if lang == "vi" else str(df))
    if n is not None:
        parts.append(f"{n} lệnh thử" if lang == "vi" else f"n={n}")
    return " · ".join(parts) if parts else str(run.get("run_id") or "—")


def batch_conclusion(
    *,
    bias: float | None,
    coverage: float | None,
    buckets: Sequence[Mapping[str, Any]],
    lang: str = "vi",
    refused_share: float | None = None,
) -> str | None:
    """Data-driven one-liner. ≥25% ADV bias (not overall); optional refused share."""
    if bias is None and coverage is None and refused_share is None:
        return None

    cov = float(coverage) if coverage is not None else None
    if cov is not None and cov > 1.5:
        cov = cov / 100.0  # accept percent inputs

    adv_row = pick_adv25_bucket(buckets)
    bucket_bias: float | None = None
    if adv_row is not None:
        try:
            raw = (
                adv_row.get("bias_bps")
                if adv_row.get("bias_bps") is not None
                else adv_row.get("bias")
            )
            if raw is not None:
                bucket_bias = float(raw)
        except (TypeError, ValueError):
            bucket_bias = None
    # Prefer ≥25% ADV bucket (by lower bound); only fall back to overall if absent.
    if adv_row is not None:
        bias_v = bucket_bias
    else:
        bias_v = bias

    refused = float(refused_share) if refused_share is not None else None
    if refused is not None and refused > 1.5:
        refused = refused / 100.0

    if lang == "en":
        parts = []
        if cov is not None and cov < 0.5:
            parts.append(
                f"in-band rate {f_num(cov * 100, 0)}% — model poorly calibrated"
            )
        if bias_v is not None and bias_v < -0.5:
            parts.append(
                f"bias {f_num(bias_v, 1)} bps at ≥25% ADV = over-forecast for large orders "
                "(realized IS below forecast; bias = realized − forecast)"
            )
        elif bias_v is not None and bias_v > 0.5:
            parts.append(
                f"bias {f_num(bias_v, 1)} bps at ≥25% ADV = under-forecast for large orders"
            )
        if refused is not None and refused > 0:
            parts.append(f"phantom share {f_num(refused * 100, 1)}%")
        return (
            "; ".join(parts) + "."
            if parts
            else (
                f"Mean bias {f_num(bias_v, 1)} bps."
                if bias_v is not None
                else None
            )
        )

    parts = []
    if cov is not None and cov < 0.5:
        parts.append(
            f"tỷ lệ nằm trong dải {f_num(cov * 100, 0, vi=True)}% — mô hình hiệu chỉnh kém"
        )
    if bias_v is not None and bias_v < -0.5:
        parts.append(
            f"độ lệch {f_num(bias_v, 1, vi=True)} bps ở nhóm ≥25 % ADV = dự báo cao hơn thực tế "
            "cho lệnh lớn (độ lệch = IS thực hiện − dự báo)"
        )
    elif bias_v is not None and bias_v > 0.5:
        parts.append(
            f"độ lệch {f_num(bias_v, 1, vi=True)} bps ở nhóm ≥25 % ADV = dự báo thấp hơn thực tế"
        )
    if refused is not None and refused > 0:
        parts.append(f"Thanh khoản ảo {f_num(refused * 100, 1, vi=True)}%")
    if not parts:
        if bias_v is None:
            return None
        parts.append(f"Độ lệch trung bình {f_num(bias_v, 1, vi=True)} bps")
    return "; ".join(parts) + "."


def bucket_label(name: str, *, lang: str = "vi") -> str:
    """Normalize bucket names → «0–1 % ADV» / «≥25 % ADV» (vi decimal comma)."""
    raw = str(name or "").strip()
    u = raw.upper().replace("_", " ")
    # [25%,∞) participation buckets
    m = re.match(
        r"\[(\d+(?:[.,]\d+)?)\s*%?\s*[,;–\-]\s*(\d+(?:[.,]\d+)?|∞|INF)\s*%?\s*\)",
        u,
    )
    if m:
        lo = m.group(1).replace(".", ",") if lang == "vi" else m.group(1).replace(",", ".")
        hi_raw = m.group(2)
        if hi_raw in {"∞", "INF"}:
            return f"≥{lo} % ADV" if lang == "vi" else f"≥{lo}% ADV"
        hi = (
            hi_raw.replace(".", ",")
            if lang == "vi"
            else hi_raw.replace(",", ".")
        )
        return f"{lo}–{hi} % ADV" if lang == "vi" else f"{lo}–{hi}% ADV"
    if "ADV" in u:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*%?\s*ADV", u)
        if m:
            pct = m.group(1).replace(".", ",") if lang == "vi" else m.group(1)
            return f"≥{pct} % ADV" if lang == "vi" else f"≥{pct}% ADV"
        m2 = re.search(r"(\d+(?:[.,]\d+)?)", u)
        if m2:
            pct = m2.group(1).replace(".", ",") if lang == "vi" else m2.group(1)
            return f"{pct} % ADV" if lang == "vi" else f"{pct}% ADV"
    return raw
