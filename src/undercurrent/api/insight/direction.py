"""FORMULAS §A6 UI — amount verb from signed ΣΔNFV; class label separate.

r19a9 B: verb follows the **sign of the amount**, never the class label.
Until §A6 dominance (MIXED) is locked, labels may disagree with the money verb.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from undercurrent.api.insight.pack import f_num, f_ty

Direction = Literal["buy", "sell", "neutral"]

_ACCUM = ("ACCUMULATION",)
_DIST = ("DISTRIBUTION",)

# Same floor as Overview AlertsFeed when window ΣΔNFV is missing (§A3 scale).
_Z_A_FLOOR_VND = 50_000_000.0


def class_direction(class_code: str | None) -> Direction:
    """Direction implied by class code (label only — not for amount verbs)."""
    u = (class_code or "").upper()
    if any(a in u for a in _ACCUM):
        return "buy"
    if any(a in u for a in _DIST):
        return "sell"
    return "neutral"


def cusum_direction(s_pos: float, s_neg: float, *, h: float = 4.0) -> Direction:
    """Dominant CUSUM leg (preview of proposed §A6 dominance)."""
    if s_pos > h and s_pos >= s_neg:
        return "buy"
    if s_neg > h and s_neg > s_pos:
        return "sell"
    if s_pos > s_neg and s_pos > 0.05:
        return "buy"
    if s_neg > s_pos and s_neg > 0.05:
        return "sell"
    return "neutral"


def labelled_cusum(class_code: str | None, s_pos: float, s_neg: float) -> float:
    """CUSUM of the labelled side (alert value)."""
    d = class_direction(class_code)
    if d == "buy":
        return float(s_pos)
    if d == "sell":
        return float(s_neg)
    return max(float(s_pos), float(s_neg))


def _run_window_dnfv(ex: Mapping[str, Any]) -> float | None:
    for k in ("run_dnfv_vnd", "window_dnfv_vnd"):
        v = ex.get(k)
        if v is None:
            continue
        try:
            return float(v)
        except (TypeError, ValueError):
            continue
    return None


def signed_window_amount(
    explanation: Mapping[str, Any] | None,
    *,
    s_pos: float = 0.0,
    s_neg: float = 0.0,
) -> float | None:
    """Signed ΣΔNFV for the stated window; invent from dominant S if missing."""
    ex = dict(explanation or {})
    amt = _run_window_dnfv(ex)
    if amt is not None:
        return amt
    # Last-bar alone is not the window — only use as weak fallback when |dnfv| large
    for k in ("dnfv_vnd", "delta_nfv"):
        v = ex.get(k)
        if v is None:
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if abs(f) >= 0.25 * _Z_A_FLOOR_VND:
            # Prefer dominant-S invention when last bar is tiny vs CUSUM
            s_max = max(abs(s_pos), abs(s_neg))
            if s_max >= 3 and abs(f) < 0.25 * s_max * _Z_A_FLOOR_VND:
                break
            return f
    s_max = max(abs(s_pos), abs(s_neg))
    if s_max < 3:
        return None
    # Sign from dominant CUSUM leg (not class label)
    sign = -1.0 if s_neg > s_pos else 1.0
    return sign * s_max * _Z_A_FLOOR_VND


def verb_from_amount(amount: float | None) -> Direction:
    if amount is None:
        return "neutral"
    if amount > 0:
        return "buy"
    if amount < 0:
        return "sell"
    return "neutral"


def _window_minutes(ex: Mapping[str, Any]) -> int | None:
    """CUSUM run length (run start → alert bar). Never slot − alert time."""
    n_min = ex.get("window_min") or ex.get("n_bars")
    try:
        if n_min is not None:
            n = int(n_min)
            return n if n > 0 else None
    except (TypeError, ValueError):
        pass
    return None


def _session_nfv(ex: Mapping[str, Any], session_nfv: float | None) -> float | None:
    if session_nfv is not None:
        try:
            return float(session_nfv)
        except (TypeError, ValueError):
            pass
    for k in ("session_nfv_vnd", "nfv_vnd", "nfv_d"):
        if ex.get(k) is not None:
            try:
                return float(ex[k])
            except (TypeError, ValueError):
                continue
    return None


def explain_alert_direction(
    *,
    symbol: str,
    class_code: str | None,
    explanation: Mapping[str, Any] | None,
    lang: str = "vi",
    started_at: str | None = None,
    as_of: str | None = None,
    session_nfv: float | None = None,
) -> str:
    """Diễn giải: verb from signed amount; CUSUM vs h; run-window minutes."""
    del started_at, as_of  # window is run length, not slot − alert time
    ex = dict(explanation or {})
    s_pos = float(ex.get("s_pos") or 0)
    s_neg = float(ex.get("s_neg") or 0)
    h = float(ex.get("h") or 4.0)
    amount = signed_window_amount(ex, s_pos=s_pos, s_neg=s_neg)
    direction = verb_from_amount(amount)

    n_min_i = _window_minutes(ex)
    sess = _session_nfv(ex, session_nfv)

    cusum = labelled_cusum(class_code, s_pos, s_neg)
    if cusum <= 0:
        cusum = max(s_pos, s_neg)

    opposite = (
        amount is not None
        and sess is not None
        and amount != 0
        and sess != 0
        and (amount > 0) != (sess > 0)
    )

    if lang == "en":
        mins = (
            f"over the last {n_min_i} min"
            if n_min_i
            else "over the signal window"
        )
        label_dir = class_direction(class_code)
        if amount is None:
            return (
                f"{symbol}: CUSUM signal {f_num(cusum, 1)} "
                f"(threshold {f_num(h, 0)})"
            )
        if label_dir == "buy" and amount < 0 and abs(amount) >= 1e6:
            line = (
                f"{symbol}: foreign selling pressure eased vs its own baseline "
                f"(still net sold {f_ty(abs(amount), vi=False)} {mins})"
            )
        elif label_dir == "sell" and amount > 0 and abs(amount) >= 1e6:
            line = (
                f"{symbol}: foreign buying pressure eased vs its own baseline "
                f"(still net bought {f_ty(abs(amount), vi=False)} {mins})"
            )
        else:
            side = (
                "net bought"
                if direction == "buy"
                else "net sold"
                if direction == "sell"
                else "net flow"
            )
            mon = f" {f_ty(abs(amount), vi=False)}"
            line = f"{symbol}: foreign {side}{mon} {mins}"
        if cusum > 0:
            line += f"; CUSUM {f_num(cusum, 1)} (threshold {f_num(h, 0)})"
        if opposite and sess is not None:
            opp = "bought" if sess > 0 else "sold"
            line += f"; session so far net {opp} {f_ty(abs(sess), vi=False)}"
        return line

    label_dir = class_direction(class_code)
    mins = f"trong {n_min_i} phút qua" if n_min_i else "trong cửa sổ tín hiệu"
    # Never emit "bán/mua ròng" without a VND amount
    if amount is None:
        cusum_s = f_num(cusum, 1, vi=True)
        h_s = f_num(h, 0, vi=True)
        return f"{symbol}: tín hiệu CUSUM {cusum_s} (ngưỡng {h_s})"
    # Label vs window sign disagree: CUSUM is baseline-relative (force eased, still net)
    if (
        label_dir == "buy"
        and amount < 0
        and abs(amount) >= 1e6
    ):
        line = (
            f"{symbol}: lực bán của khối ngoại giảm so với nhịp thường "
            f"(vẫn bán ròng {f_ty(abs(amount), vi=True)} {mins})"
        )
    elif (
        label_dir == "sell"
        and amount > 0
        and abs(amount) >= 1e6
    ):
        line = (
            f"{symbol}: lực mua của khối ngoại giảm so với nhịp thường "
            f"(vẫn mua ròng {f_ty(abs(amount), vi=True)} {mins})"
        )
    else:
        side = (
            "mua" if direction == "buy" else "bán" if direction == "sell" else "giao dịch"
        )
        mon = f" {f_ty(abs(amount), vi=True)}"
        line = f"{symbol}: khối ngoại {side} ròng{mon} {mins}"
    if cusum > 0:
        line += f"; CUSUM {f_num(cusum, 1, vi=True)} (ngưỡng {f_num(h, 0, vi=True)})"
    if opposite and sess is not None:
        opp = "mua" if sess > 0 else "bán"
        line += f"; cả phiên đến lúc này {opp} ròng {f_ty(abs(sess), vi=True)}"
    return line


def assert_verb_matches_amount(amount: float, line: str, *, lang: str = "vi") -> None:
    """Invariant: verb sign == amount sign."""
    if amount > 0:
        needle = "mua ròng" if lang == "vi" else "net bought"
        assert needle in line, (amount, line)
        bad = "bán ròng" if lang == "vi" else "net sold"
        # Allow disagreement clause after ';' — check head only
        assert bad not in line.split(";")[0], (amount, line)
    elif amount < 0:
        needle = "bán ròng" if lang == "vi" else "net sold"
        assert needle in line.split(";")[0], (amount, line)


def _parse_explanation(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        import json

        try:
            parsed = json.loads(raw)
        except (TypeError, ValueError, json.JSONDecodeError):
            return {}
        return dict(parsed) if isinstance(parsed, dict) else {}
    if isinstance(raw, Mapping):
        return dict(raw)
    return {}


def enrich_foreign_alert_explain(
    alert: dict[str, Any],
    *,
    symbol: str | None = None,
    session_nfv: float | None = None,
) -> dict[str, Any]:
    """Attach explain_vi / explain_en (FORMULAS §A6 UI) onto an open_alert dict."""
    out = dict(alert)
    sym = str(symbol or out.get("symbol") or "?")
    cls = out.get("alert_type") or out.get("class") or out.get("kind")
    ex = _parse_explanation(out.get("explanation"))
    sess = session_nfv
    if sess is None and out.get("session_nfv_vnd") is not None:
        try:
            sess = float(out["session_nfv_vnd"])
        except (TypeError, ValueError):
            sess = None
    out["explain_vi"] = explain_alert_direction(
        symbol=sym,
        class_code=str(cls) if cls else None,
        explanation=ex,
        lang="vi",
        session_nfv=sess,
    )
    out["explain_en"] = explain_alert_direction(
        symbol=sym,
        class_code=str(cls) if cls else None,
        explanation=ex,
        lang="en",
        session_nfv=sess,
    )
    return out


def enrich_ranking_alert_explains(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mutate-copy ranking rows so every open_alert carries explain_vi/en."""
    out: list[dict[str, Any]] = []
    for r in rows:
        row = dict(r)
        sess = row.get("session_nfv_vnd")
        try:
            sess_f = float(sess) if sess is not None else None
        except (TypeError, ValueError):
            sess_f = None
        alerts = []
        for a in row.get("open_alerts") or []:
            if isinstance(a, dict):
                alerts.append(
                    enrich_foreign_alert_explain(
                        a, symbol=str(row.get("symbol") or ""), session_nfv=sess_f
                    )
                )
            else:
                alerts.append(a)
        row["open_alerts"] = alerts
        out.append(row)
    return out


def enrich_book_alert_explain(alert: dict[str, Any]) -> dict[str, Any]:
    """Attach explain_vi/en for Module B PULL/WALL rows shown on Overview."""
    from undercurrent.api.insight.pack import f_int

    out = dict(alert)
    sym = str(out.get("symbol") or "?")
    typ = str(out.get("alert_type") or out.get("class") or out.get("kind") or "").upper()
    ex = _parse_explanation(out.get("explanation"))
    qty = ex.get("net_cancel")
    if qty is None:
        qty = ex.get("qty") or out.get("net_cancel") or out.get("qty")
    try:
        q = float(qty) if qty is not None else None
    except (TypeError, ValueError):
        q = None
    if typ == "PULL" and q is not None and q == q:
        out["explain_vi"] = f"{sym}: rút {f_int(q, vi=True)} cp (sổ lệnh)"
        out["explain_en"] = f"{sym}: pulled {f_int(q, vi=False)} sh (book pull)"
    elif typ == "WALL":
        out["explain_vi"] = f"{sym}: tường thanh khoản"
        out["explain_en"] = f"{sym}: liquidity wall"
    else:
        out["explain_vi"] = out.get("explain_vi") or "—"
        out["explain_en"] = out.get("explain_en") or "—"
    return out


def enrich_book_payload_explains(payload: dict[str, Any]) -> dict[str, Any]:
    """Attach explain_* onto book day alerts + ranking rows."""
    out = dict(payload)
    if out.get("alerts"):
        out["alerts"] = [
            enrich_book_alert_explain(dict(a)) if isinstance(a, dict) else a
            for a in out["alerts"]
        ]
    if out.get("ranking"):
        out["ranking"] = [
            enrich_book_alert_explain(dict(a)) if isinstance(a, dict) else a
            for a in out["ranking"]
        ]
    return out
