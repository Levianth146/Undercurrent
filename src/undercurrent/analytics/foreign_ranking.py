"""FORMULAS §A11 — ranking snapshot used by foreign report + F008 API."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.analytics.foreign_flow import RankRow, rank_equities
from undercurrent.execution.format_out import fmt_bps


def _round2(x: Any) -> float | None:
    if x is None:
        return None
    return round(float(x), 2)


def _parse_details(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return data if isinstance(data, dict) else {}
    return {}


def _s_display(row: dict[str, Any]) -> tuple[str, float | None]:
    cls = row.get("class") or ""
    sp = row.get("s_pos")
    sn = row.get("s_neg")
    if isinstance(cls, str) and cls.endswith("DISTRIBUTION"):
        return "S−", _round2(sn)
    if isinstance(cls, str) and cls.endswith("ACCUMULATION"):
        return "S+", _round2(sp)
    spf = float(sp or 0.0)
    snf = float(sn or 0.0)
    return "S", _round2(max(spf, snf))


def ranking_at(
    conn: Connection,
    *,
    session_date: date | str,
    as_of: datetime,
    config_hash: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Rank equities at ``as_of`` — same content/order as reports/foreign/<date>.md.

    Returns rows with: rank, symbol, class, s_pos, s_neg, s_label, s_display,
    z_a / abs_z, warmup, quality_flags, open_alerts.
    """
    d = session_date if isinstance(session_date, date) else date.fromisoformat(str(session_date))
    params: dict[str, Any] = {"d": d, "t": as_of}
    hash_filter = ""
    if config_hash:
        params["h"] = config_hash
        hash_filter = "AND config_hash = :h"

    rows = conn.execute(
        text(
            f"""
            SELECT DISTINCT ON (symbol, name) symbol, name, value, details, ts
            FROM analytics.metric
            WHERE session_date = :d
              AND ts <= :t
              AND name IN ('A.cusum_pos', 'A.cusum_neg', 'A.z')
              {hash_filter}
            ORDER BY symbol, name, ts DESC
            """
        ),
        params,
    ).mappings().all()

    by_sym: dict[str, dict[str, Any]] = {}
    for r in rows:
        s = by_sym.setdefault(r["symbol"], {"symbol": r["symbol"]})
        s[r["name"]] = r["value"]
        det = _parse_details(r["details"])
        if det.get("class") is not None:
            s["class"] = det.get("class")
        wu = det.get("warmup") or []
        if isinstance(wu, list):
            s["warmup"] = "WARMUP_SAME_SESSION" in wu or bool(wu)
        else:
            s["warmup"] = bool(wu)
        qf = det.get("quality_flags")
        if isinstance(qf, list):
            s["quality_flags"] = list(qf)

    # Bar quality_flags at/before as_of (1m bars)
    bar_rows = conn.execute(
        text(
            f"""
            SELECT DISTINCT ON (symbol) symbol, quality_flags
            FROM analytics.bar
            WHERE session_date = :d
              AND bar_sec = 60
              AND bar_end <= :t
              {hash_filter}
            ORDER BY symbol, bar_end DESC
            """
        ),
        params,
    ).mappings().all()
    for br in bar_rows:
        sym = str(br["symbol"])
        if sym not in by_sym:
            continue
        flags = br["quality_flags"]
        if flags is None:
            continue
        if isinstance(flags, str):
            try:
                flags = json.loads(flags)
            except json.JSONDecodeError:
                flags = [flags]
        if isinstance(flags, list) and "quality_flags" not in by_sym[sym]:
            by_sym[sym]["quality_flags"] = list(flags)

    # Open Module A alerts at as_of
    alert_rows = conn.execute(
        text(
            f"""
            SELECT symbol, alert_type, severity, ts
            FROM analytics.alert
            WHERE session_date = :d
              AND module = 'A'
              AND ts <= :t
              AND (ended_at IS NULL OR ended_at > :t)
              {hash_filter}
            ORDER BY symbol, ts
            """
        ),
        params,
    ).mappings().all()
    open_by_sym: dict[str, list[dict[str, Any]]] = {}
    for a in alert_rows:
        open_by_sym.setdefault(str(a["symbol"]), []).append(
            {
                "alert_type": a["alert_type"],
                "severity": a["severity"],
                "ts": a["ts"],
            }
        )

    ranked = rank_equities(
        [
            RankRow(
                symbol=s["symbol"],
                class_name=s.get("class") if s.get("class") != "FLOW_SPIKE" else None,
                s_pos=float(s.get("A.cusum_pos") or 0.0),
                s_neg=float(s.get("A.cusum_neg") or 0.0),
                z_a=float(s["A.z"]) if s.get("A.z") is not None else None,
                warmup_or_degraded=bool(s.get("warmup")),
            )
            for s in by_sym.values()
        ]
    )
    out: list[dict[str, Any]] = []
    for i, rr in enumerate(ranked, 1):
        src = by_sym[rr.symbol]
        row: dict[str, Any] = {
            "rank": i,
            "symbol": rr.symbol,
            "class": rr.class_name,
            "s_pos": _round2(rr.s_pos),
            "s_neg": _round2(rr.s_neg),
            "z_a": fmt_bps(rr.z_a),  # 2 dp number
            "abs_z": _round2(abs(rr.z_a) if rr.z_a is not None else None),
            "warmup": rr.warmup_or_degraded,
            "quality_flags": list(src.get("quality_flags") or []),
            "open_alerts": open_by_sym.get(rr.symbol, []),
        }
        label, sval = _s_display(row)
        row["s_label"] = label
        row["s_display"] = sval
        out.append(row)
        if limit is not None and len(out) >= limit:
            break
    return out
