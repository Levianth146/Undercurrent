"""CLI: reports/foreign/YYYY-MM-DD.md + .json — FORMULAS §A11 / FR-018."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text

from undercurrent.store.db import make_engine

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
DISCLAIMER = "Công cụ phân tích học thuật, không phải khuyến nghị đầu tư."
FIXED_TIMES = ("09:30", "10:30", "11:25", "13:30", "14:25")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="undercurrent-foreign-report")
    p.add_argument("--date", required=True)
    p.add_argument("--at", default=None, help="HH:MM extra ranking snapshot")
    p.add_argument("--out-dir", default="reports/foreign")
    p.add_argument("--format", default="both", choices=["md", "json", "both"])
    return p.parse_args(argv)


def _as_of(d: date, hhmm: str) -> datetime:
    hh, mm = hhmm.split(":")
    return datetime.combine(d, time(int(hh), int(mm)), tzinfo=HCM)


def _load_payload(session_date: str) -> dict[str, Any] | None:
    eng = make_engine()
    with eng.connect() as conn:
        metrics = conn.execute(
            text(
                "SELECT ts, symbol, name, value, details, config_hash "
                "FROM analytics.metric WHERE session_date = :d AND name LIKE 'A.%' "
                "ORDER BY ts, symbol, name"
            ),
            {"d": session_date},
        ).mappings().all()
        if not metrics:
            return None
        alerts = conn.execute(
            text(
                "SELECT ts, symbol, alert_type, severity, explanation, ended_at, "
                "parent_alert_id, config_hash "
                "FROM analytics.alert WHERE session_date = :d AND module = 'A' "
                "ORDER BY ts, symbol"
            ),
            {"d": session_date},
        ).mappings().all()
    return {
        "session_date": session_date,
        "disclaimer": DISCLAIMER,
        "metrics_count": len(metrics),
        "alerts": [dict(a) for a in alerts],
        "alert_counts": _count_alerts(alerts),
        "fixed_times": list(FIXED_TIMES),
    }


def _count_alerts(alerts: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    for a in alerts:
        t = a["alert_type"]
        out[t] = out.get(t, 0) + 1
    return out


def _round2(x: Any) -> float | None:
    if x is None:
        return None
    return round(float(x), 2)


def _s_display(row: dict[str, Any]) -> tuple[str, float | None]:
    """S⁻ for *_DISTRIBUTION, S⁺ for accumulation, max(S⁺,S⁻) for neutral."""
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


def _fmt_hcm(ts: Any) -> str:
    if ts is None:
        return ""
    if isinstance(ts, str):
        try:
            parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            return ts
        return parsed.astimezone(HCM).isoformat()
    if isinstance(ts, datetime):
        return ts.astimezone(HCM).isoformat()
    return str(ts)


def _render_md(payload: dict[str, Any], rankings: dict[str, list[dict[str, Any]]]) -> str:
    lines = [
        f"# Radar dòng ngoại — {payload['session_date']}",
        "",
        DISCLAIMER,
        "",
        "## Xếp hạng theo thời điểm",
        "",
    ]
    for t, rows in rankings.items():
        lines.append(f"### {t}")
        for i, r in enumerate(rows, 1):
            mark = " [warmup]" if r.get("warmup") else ""
            label, sval = _s_display(r)
            za = _round2(r.get("abs_z"))
            lines.append(
                f"{i}. {r['symbol']} class={r.get('class')} "
                f"{label}= {sval} |zA|={za}{mark}"
            )
        lines.append("")
    lines.append("## Cảnh báo")
    lines.append("")
    for a in payload["alerts"]:
        lines.append(
            f"- {_fmt_hcm(a['ts'])} {a['symbol']} {a['alert_type']} {a['severity']} "
            f"ended={_fmt_hcm(a.get('ended_at')) or None}"
        )
    lines.append("")
    lines.append("## Số lượng cảnh báo")
    for k, v in payload["alert_counts"].items():
        lines.append(f"- {k}: {v}")
    lines.append("")
    sanity = payload.get("sanity") or {}
    if sanity:
        lines.append("## Sanity (Module A)")
        lines.append("")
        lines.append(f"- Tổng cảnh báo: {sanity.get('alerts_total')}")
        lines.append(f"- max |zA|: {sanity.get('max_abs_z')}")
        lines.append(f"- max S⁺: {sanity.get('max_s_pos')}")
        lines.append(f"- max S⁻: {sanity.get('max_s_neg')}")
        lines.append("- Cảnh báo / mã:")
        for sym, n in sorted(
            (sanity.get("alerts_per_symbol") or {}).items(),
            key=lambda kv: (-kv[1], kv[0]),
        ):
            lines.append(f"  - {sym}: {n}")
        lines.append("")
    return "\n".join(lines)


def _ranking_from_db(session_date: str, as_of: datetime) -> list[dict[str, Any]]:
    """Simple ranking from latest A.cusum / A.z / details.class at as_of."""
    eng = make_engine()
    with eng.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT DISTINCT ON (symbol, name) symbol, name, value, details, ts
                FROM analytics.metric
                WHERE session_date = :d AND ts <= :t
                  AND name IN ('A.cusum_pos','A.cusum_neg','A.z')
                ORDER BY symbol, name, ts DESC
                """
            ),
            {"d": session_date, "t": as_of},
        ).mappings().all()
    by_sym: dict[str, dict[str, Any]] = {}
    for r in rows:
        s = by_sym.setdefault(r["symbol"], {"symbol": r["symbol"]})
        s[r["name"]] = r["value"]
        det = r["details"] or {}
        if isinstance(det, str):
            det = json.loads(det)
        s["class"] = det.get("class")
        wu = det.get("warmup") or []
        if isinstance(wu, list):
            s["warmup"] = "WARMUP_SAME_SESSION" in wu
        else:
            s["warmup"] = bool(wu)
    from undercurrent.analytics.foreign_flow import RankRow, rank_equities

    ranked = rank_equities(
        [
            RankRow(
                symbol=s["symbol"],
                class_name=s.get("class") if s.get("class") != "FLOW_SPIKE" else None,
                s_pos=float(s.get("A.cusum_pos") or 0.0),
                s_neg=float(s.get("A.cusum_neg") or 0.0),
                z_a=s.get("A.z"),
                warmup_or_degraded=bool(s.get("warmup")),
            )
            for s in by_sym.values()
        ]
    )
    out: list[dict[str, Any]] = []
    for rr in ranked:
        row: dict[str, Any] = {
            "symbol": rr.symbol,
            "class": rr.class_name,
            "s_pos": _round2(rr.s_pos),
            "s_neg": _round2(rr.s_neg),
            "abs_z": _round2(abs(rr.z_a) if rr.z_a is not None else None),
            "warmup": rr.warmup_or_degraded,
        }
        label, sval = _s_display(row)
        row["s_label"] = label
        row["s_display"] = sval
        out.append(row)
    return out


def _sanity_from_db(session_date: str) -> dict[str, Any]:
    eng = make_engine()
    with eng.connect() as conn:
        alerts = conn.execute(
            text(
                "SELECT symbol FROM analytics.alert "
                "WHERE session_date = :d AND module = 'A'"
            ),
            {"d": session_date},
        ).fetchall()
        zs = conn.execute(
            text(
                "SELECT MAX(ABS(value)) FROM analytics.metric "
                "WHERE session_date = :d AND name = 'A.z' AND value IS NOT NULL"
            ),
            {"d": session_date},
        ).scalar()
        sp = conn.execute(
            text(
                "SELECT MAX(value) FROM analytics.metric "
                "WHERE session_date = :d AND name = 'A.cusum_pos'"
            ),
            {"d": session_date},
        ).scalar()
        sn = conn.execute(
            text(
                "SELECT MAX(value) FROM analytics.metric "
                "WHERE session_date = :d AND name = 'A.cusum_neg'"
            ),
            {"d": session_date},
        ).scalar()
    per: dict[str, int] = {}
    for (sym,) in alerts:
        per[str(sym)] = per.get(str(sym), 0) + 1
    return {
        "alerts_total": len(alerts),
        "alerts_per_symbol": per,
        "max_abs_z": float(zs or 0.0),
        "max_s_pos": float(sp or 0.0),
        "max_s_neg": float(sn or 0.0),
    }


def run_report(
    args: argparse.Namespace,
    *,
    sanity: dict[str, Any] | None = None,
) -> int:
    try:
        d = date.fromisoformat(args.date)
    except ValueError:
        return 2
    payload = _load_payload(args.date)
    if payload is None:
        print("no Module A metrics for date", file=sys.stderr)
        return 3
    payload["sanity"] = sanity or _sanity_from_db(args.date)
    times = list(FIXED_TIMES)
    if args.at:
        times.append(args.at)
    rankings = {t: _ranking_from_db(args.date, _as_of(d, t)) for t in times}
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    # Alert timestamps → Asia/Ho_Chi_Minh ISO strings for both md and json
    alerts_hcm = []
    for a in payload["alerts"]:
        row = dict(a)
        row["ts"] = _fmt_hcm(a["ts"])
        row["ended_at"] = _fmt_hcm(a.get("ended_at")) if a.get("ended_at") else None
        alerts_hcm.append(row)
    payload = {**payload, "alerts": alerts_hcm}
    body = {**payload, "rankings": rankings, "timezone": "Asia/Ho_Chi_Minh"}

    def _ser(o: Any) -> Any:
        if isinstance(o, datetime):
            return o.astimezone(HCM).isoformat()
        if isinstance(o, date):
            return o.isoformat()
        raise TypeError(type(o))

    if args.format in ("json", "both"):
        (out / f"{args.date}.json").write_text(
            json.dumps(body, default=_ser, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    if args.format in ("md", "both"):
        (out / f"{args.date}.md").write_text(_render_md(payload, rankings), encoding="utf-8")
    print(f"wrote reports for {args.date} → {out}")
    return 0


def main(argv: list[str] | None = None) -> None:
    try:
        args = _parse_args(argv)
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 2
        raise SystemExit(code) from e
    try:
        raise SystemExit(run_report(args))
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"fatal: {exc}", file=sys.stderr)
        raise SystemExit(10) from exc


if __name__ == "__main__":
    main()
