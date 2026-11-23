"""Session book integrity report — reports/book/YYYY-MM-DD.md + .json.

FORMULAS §B11–§B13 rankings; contracts/cli.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.analytics.alerts import ACADEMIC_DISCLAIMER_VI

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
DISCLAIMER = ACADEMIC_DISCLAIMER_VI
FIXED_TIMES = ("09:30", "10:30", "11:25", "13:30", "14:25")
_SEV = {"HIGH": 0, "WARN": 1, "INFO": 2}

LIMITATIONS_BLURB = (
    "Chỉ 3 mức sổ lệnh dạng snapshot; không thấy lệnh đơn lẻ / iceberg; "
    "độ sâu rút ngoài cửa sổ nhìn thấy là không quan sát được; "
    "phân bổ khớp lệnh theo mức là gần đúng (FORMULAS §B)."
)


def rank_trap_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order: severity HIGH→WARN→INFO, then |zCR| desc, then symbol asc, side asc."""

    def key(r: dict[str, Any]) -> tuple[Any, ...]:
        sev = _SEV.get(str(r.get("severity") or "INFO"), 9)
        z = r.get("z_cr")
        abs_z = -abs(float(z)) if z is not None else 0.0
        # None z sorts last within severity: use flag after abs
        z_missing = 1 if z is None else 0
        return (sev, z_missing, abs_z, str(r.get("symbol") or ""), str(r.get("side") or ""))

    return sorted(rows, key=key)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="undercurrent-book-report")
    p.add_argument("--date", required=True, help="Session date YYYY-MM-DD")
    p.add_argument("--at", default=None, help="Optional extra as-of HH:MM")
    p.add_argument("--out-dir", type=Path, default=Path("reports/book"))
    p.add_argument("--format", choices=("md", "json", "both"), default="both")
    return p.parse_args(argv)


def _as_of(d: date, hhmm: str) -> datetime:
    hh, mm = hhmm.split(":")
    return datetime.combine(d, time(int(hh), int(mm)), tzinfo=HCM)


def _alert_row_view(a: dict[str, Any]) -> dict[str, Any]:
    exp = a.get("explanation") or {}
    if isinstance(exp, str):
        try:
            exp = json.loads(exp)
        except json.JSONDecodeError:
            exp = {}
    return {
        "symbol": a.get("symbol"),
        "side": a.get("side") or exp.get("side"),
        "severity": a.get("severity"),
        "z_cr": exp.get("z_cr"),
        "ts": a.get("ts"),
        "ended_at": a.get("ended_at"),
        "warmup": exp.get("warmup") or [],
        "pull_count_5m": exp.get("pull_count_5m"),
        "thin_book_opposite": exp.get("thin_book_opposite"),
    }


def build_rankings(
    alerts: list[dict[str, Any]],
    *,
    session_date: date,
    extra_at: str | None = None,
) -> dict[str, list[dict[str, Any]]]:
    times = list(FIXED_TIMES)
    if extra_at and extra_at not in times:
        times.append(extra_at)
    out: dict[str, list[dict[str, Any]]] = {}
    views = [_alert_row_view(a) for a in alerts]
    for hhmm in times:
        asof = _as_of(session_date, hhmm)
        active: list[dict[str, Any]] = []
        for v in views:
            ts = v.get("ts")
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if not isinstance(ts, datetime):
                continue
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=HCM)
            ended = v.get("ended_at")
            if isinstance(ended, str):
                ended = datetime.fromisoformat(ended.replace("Z", "+00:00"))
            if ts <= asof and (ended is None or ended > asof):
                active.append(v)
        out[hhmm] = rank_trap_rows(active)
    return out


def split_warmup(alerts: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    warm: list[dict[str, Any]] = []
    validated: list[dict[str, Any]] = []
    for a in alerts:
        v = _alert_row_view(a)
        wu = v.get("warmup") or []
        if "WARMUP_SAME_SESSION" in wu:
            warm.append(v)
        else:
            validated.append(v)
    return warm, validated


def render_markdown(
    *,
    session_date: str,
    rankings: dict[str, list[dict[str, Any]]],
    warm: list[dict[str, Any]],
    validated: list[dict[str, Any]],
    pulls: list[dict[str, Any]],
    day_rows: list[dict[str, Any]],
    pull_diagnostics: list[dict[str, Any]] | None = None,
) -> str:
    lines = [
        f"# Toàn vẹn sổ lệnh — {session_date}",
        "",
        DISCLAIMER,
        "",
        f"_{LIMITATIONS_BLURB}_",
        "",
        "## Xếp hạng theo thời điểm",
        "",
    ]
    for t, rows in rankings.items():
        lines.append(f"### {t}")
        if not rows:
            lines.append("_Không có bẫy thanh khoản đang mở._")
            lines.append("")
            continue
        lines.append("| Mã | Side | Severity | zCR |")
        lines.append("|---|---|---|---|")
        for r in rows:
            z = r.get("z_cr")
            z_s = f"{float(z):.2f}" if z is not None else "—"
            lines.append(
                f"| {r.get('symbol')} | {r.get('side')} | {r.get('severity')} | {z_s} |"
            )
        lines.append("")

    lines.extend(["## Bẫy đã xác thực", ""])
    if not validated:
        lines.append("_Không có._")
    else:
        for r in validated:
            lines.append(
                f"- {r.get('symbol')} {r.get('side')} {r.get('severity')} "
                f"(zCR={r.get('z_cr')})"
            )
    lines.extend(["", "## Warm-up (cùng phiên)", ""])
    if not warm:
        lines.append("_Không có._")
    else:
        for r in warm:
            lines.append(f"- {r.get('symbol')} {r.get('side')} {r.get('severity')} (warm-up)")

    lines.extend(["", "## Bảng ngày theo mã", ""])
    if day_rows:
        lines.append("| Mã | Thin | τ median | AMBIGUOUS_EXEC | Pulls |")
        lines.append("|---|---|---|---|---|")
        for r in day_rows:
            tau = r.get("tau_med")
            if tau is None:
                tau_s = "None"
            else:
                # F006: τ median 2 dp (avoid 7.859785000000001 float noise)
                tau_s = f"{round(float(tau), 2):.2f}"
            lines.append(
                f"| {r.get('symbol')} | {r.get('thin')} | {tau_s} | "
                f"{r.get('ambiguous')} | {r.get('pulls')} |"
            )
    else:
        lines.append("_Chưa có số liệu._")

    lines.extend(["", "## Danh sách pull để kiểm tra", ""])
    if not pulls:
        lines.append("_Không có PULL._")
        if pull_diagnostics:
            lines.extend(
                [
                    "",
                    "### Vì sao không có pull (theo mã)",
                    "",
                    (
                        "| Mã | PULL BID | PULL ASK | Wall BID | Wall ASK "
                        "| Why BID | Why ASK | STALE_BOOK |"
                    ),
                    "|---|---|---|---|---|---|---|---|",
                ]
            )
            for d in pull_diagnostics:
                lines.append(
                    f"| {d.get('symbol')} | {d.get('pulls_bid')} | {d.get('pulls_ask')} | "
                    f"{d.get('wall_candidates_bid')} | {d.get('wall_candidates_ask')} | "
                    f"{d.get('why_bid')} | {d.get('why_ask')} | {d.get('stale_book', 0)} |"
                )
    else:
        lines.append(
            "| event_id | Mã | Side | t0 | wall at t0 | pulled (net) | qty_vnd | "
            "dist_before | dist_after |"
        )
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for p in pulls:
            det = p.get("details") or {}
            if isinstance(det, str):
                import json

                try:
                    det = json.loads(det)
                except json.JSONDecodeError:
                    det = {}
            wall_qty = det.get("wall_qty_t0", p.get("qty"))
            net_c = det.get("net_cancel")
            lines.append(
                f"| {p.get('event_id')} | {p.get('symbol')} | {p.get('side')} | "
                f"{det.get('t0', p.get('ts'))} | {wall_qty} | {net_c} | "
                f"{det.get('qty_vnd')} | "
                f"{det.get('distance_ticks_before')} | {det.get('distance_ticks_after')} |"
            )
    if pull_diagnostics:
        stale_total = sum(int(d.get("stale_book") or 0) for d in pull_diagnostics)
        lines.extend(
            [
                "",
                f"## STALE_BOOK (FORMULAS §B8a) — tổng {stale_total}",
                "",
            ]
        )
        if stale_total:
            lines.append("| Mã | STALE_BOOK |")
            lines.append("|---|---|")
            for d in pull_diagnostics:
                n = int(d.get("stale_book") or 0)
                if n:
                    lines.append(f"| {d.get('symbol')} | {n} |")
    lines.append("")
    return "\n".join(lines)


def _load_from_db(session_date: str) -> dict[str, Any] | None:
    from sqlalchemy import text

    from undercurrent.execution.integrity import active_engine_config_hash
    from undercurrent.store.db import make_engine

    # Only the current engine config_hash (latest logic version) — avoid mixing
    # v2/v3/v4 rows when multiple rebuilds share a session_date.
    chash = active_engine_config_hash()
    eng = make_engine()
    with eng.connect() as conn:
        metrics = (
            conn.execute(
                text(
                    "SELECT ts, symbol, name, value, details, config_hash "
                    "FROM analytics.metric WHERE session_date = :d AND config_hash = :h "
                    "AND name LIKE 'B.%' "
                    "ORDER BY ts, symbol, name"
                ),
                {"d": session_date, "h": chash},
            )
            .mappings()
            .all()
        )
        alerts = (
            conn.execute(
                text(
                    "SELECT alert_id, ts, symbol, alert_type, severity, explanation, "
                    "ended_at, parent_alert_id, side, config_hash "
                    "FROM analytics.alert WHERE session_date = :d AND config_hash = :h "
                    "AND module = 'B' "
                    "ORDER BY ts, symbol"
                ),
                {"d": session_date, "h": chash},
            )
            .mappings()
            .all()
        )
        events = (
            conn.execute(
                text(
                    "SELECT event_id, ts, symbol, kind, side, price, qty, details "
                    "FROM analytics.book_event WHERE session_date = :d "
                    "AND config_hash = :h "
                    "ORDER BY ts, event_id"
                ),
                {"d": session_date, "h": chash},
            )
            .mappings()
            .all()
        )
    if not metrics and not alerts and not events:
        return None
    return {
        "metrics": [dict(m) for m in metrics],
        "alerts": [dict(a) for a in alerts],
        "events": [dict(e) for e in events],
    }


def build_payload(
    *,
    session_date: str,
    alerts: list[dict[str, Any]],
    events: list[dict[str, Any]],
    metrics: list[dict[str, Any]] | None = None,
    extra_at: str | None = None,
    pull_diagnostics: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    d = date.fromisoformat(session_date)
    rankings = build_rankings(alerts, session_date=d, extra_at=extra_at)
    warm, validated = split_warmup(alerts)
    pulls = [e for e in events if e.get("kind") == "PULL"]
    # day table: aggregate thin/tau/ambiguous/pulls per symbol
    by_sym: dict[str, dict[str, Any]] = {}
    for m in metrics or []:
        sym = str(m.get("symbol"))
        row = by_sym.setdefault(
            sym, {"symbol": sym, "thin": 0, "tau_med": None, "ambiguous": 0, "pulls": 0}
        )
        if m.get("name") == "B.thin_book" and m.get("value"):
            row["thin"] = max(row["thin"], int(float(m["value"])))
        if m.get("name") in ("B.tau_rec_bid", "B.tau_rec_ask") and m.get("value") is not None:
            # F006: store τ at 2 dp for report payload (md + json)
            row["tau_med"] = round(float(m["value"]), 2)
    for e in pulls:
        sym = str(e.get("symbol"))
        row = by_sym.setdefault(
            sym, {"symbol": sym, "thin": 0, "tau_med": None, "ambiguous": 0, "pulls": 0}
        )
        row["pulls"] += 1
    # Merge wall diagnostics into day table when provided
    diag_by = {str(r["symbol"]): r for r in (pull_diagnostics or [])}
    for sym, drow in by_sym.items():
        dg = diag_by.get(sym)
        if dg:
            drow["wall_candidates_bid"] = dg.get("wall_candidates_bid")
            drow["wall_candidates_ask"] = dg.get("wall_candidates_ask")
            drow["why_bid"] = dg.get("why_bid")
            drow["why_ask"] = dg.get("why_ask")
            drow["stale_book"] = dg.get("stale_book", 0)
    stale_total = sum(int(d.get("stale_book") or 0) for d in (pull_diagnostics or []))
    return {
        "session_date": session_date,
        "disclaimer": DISCLAIMER,
        "limitations": LIMITATIONS_BLURB,
        "rankings": rankings,
        "warmup_traps": warm,
        "validated_traps": validated,
        "pulls": pulls,
        "pull_diagnostics": list(pull_diagnostics or []),
        "stale_book_total": stale_total,
        "day_table": sorted(by_sym.values(), key=lambda r: str(r["symbol"])),
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entry — contracts/cli.md / exit-codes.md."""
    try:
        args = _parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        return int(code) if isinstance(code, int) else 2

    try:
        date.fromisoformat(args.date)
    except ValueError:
        print("invalid --date", file=sys.stderr)
        return 2
    if args.at is not None:
        try:
            hh, mm = args.at.split(":")
            int(hh)
            int(mm)
        except ValueError:
            print("invalid --at HH:MM", file=sys.stderr)
            return 2

    try:
        raw = _load_from_db(args.date)
    except Exception as exc:  # noqa: BLE001
        print(f"db error: {exc}", file=sys.stderr)
        return 5

    if raw is None:
        print("no book data for date", file=sys.stderr)
        return 3

    payload = build_payload(
        session_date=args.date,
        alerts=raw["alerts"],
        events=raw["events"],
        metrics=raw["metrics"],
        extra_at=args.at,
    )
    md = render_markdown(
        session_date=args.date,
        rankings=payload["rankings"],
        warm=payload["warmup_traps"],
        validated=payload["validated_traps"],
        pulls=payload["pulls"],
        day_rows=payload["day_table"],
        pull_diagnostics=payload.get("pull_diagnostics"),
    )

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.format in ("md", "both"):
        (out_dir / f"{args.date}.md").write_text(md, encoding="utf-8")
    if args.format in ("json", "both"):
        (out_dir / f"{args.date}.json").write_text(
            json.dumps(payload, indent=2, default=str), encoding="utf-8"
        )
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
