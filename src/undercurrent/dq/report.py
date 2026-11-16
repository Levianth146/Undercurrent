"""DQ session report CLI — coverage, latency (EXCHANGE), issues, duplicates."""

from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import text

from undercurrent.common.settings import get_settings
from undercurrent.store.db import make_engine


def _percentile(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    ys = sorted(xs)
    k = (len(ys) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return ys[int(k)]
    return ys[f] * (c - k) + ys[c] * (k - f)


def _latest_run_id(conn: Any, d: date) -> str | None:
    rid = conn.execute(
        text(
            """
            SELECT run_id FROM ops.dq_issue
            WHERE session_date = :d AND run_id IS NOT NULL
            ORDER BY detected_at DESC NULLS LAST, issue_id DESC
            LIMIT 1
            """
        ),
        {"d": d},
    ).scalar()
    return str(rid) if rid is not None else None


def build_report(session_date: str, *, run_id: str | None = None) -> dict[str, Any]:
    engine = make_engine()
    d = date.fromisoformat(session_date)
    with engine.connect() as conn:
        latest = run_id or _latest_run_id(conn, d)
        run_filter = "AND run_id = :rid" if latest else ""
        params: dict[str, Any] = {"d": d}
        if latest:
            params["rid"] = latest

        issue_rows = conn.execute(
            text(
                f"""
                SELECT issue_type, severity, count(*) AS c
                FROM ops.dq_issue
                WHERE session_date = :d {run_filter}
                GROUP BY issue_type, severity
                ORDER BY issue_type, severity
                """
            ),
            params,
        ).mappings().all()
        dup_rows = conn.execute(
            text(
                f"""
                SELECT symbol, details
                FROM ops.dq_issue
                WHERE session_date = :d AND issue_type = 'DUPLICATE_SUPPRESSED'
                  {run_filter}
                ORDER BY symbol
                """
            ),
            params,
        ).mappings().all()
        stats_row = conn.execute(
            text(
                f"""
                SELECT details
                FROM ops.dq_issue
                WHERE session_date = :d AND issue_type = 'PIPELINE_STATS'
                  {run_filter}
                ORDER BY detected_at DESC NULLS LAST
                LIMIT 1
                """
            ),
            params,
        ).mappings().first()
        # Latency: only EXCHANGE — without a true exchange clock delta we report n=0
        # unless recv_ts/exchange_ts differ.
        lat = conn.execute(
            text(
                """
                SELECT extract(epoch from (recv_ts - exchange_ts)) * 1000 AS ms
                FROM mkt.index_snapshot
                WHERE session_date = :d AND ts_source = 'EXCHANGE'
                  AND recv_ts IS DISTINCT FROM exchange_ts
                """
            ),
            {"d": d},
        ).scalars().all()

        stats: dict[str, Any] = {}
        if stats_row and stats_row["details"]:
            det = stats_row["details"]
            if isinstance(det, str):
                det = json.loads(det)
            stats = dict(det)

        if "frames_seen" in stats:
            frames_seen = int(stats["frames_seen"])
        else:
            frames_seen = int(
                conn.execute(
                    text(
                        f"""
                        SELECT coalesce(sum( (details->>'total')::int ),0)
                        FROM ops.dq_issue WHERE session_date=:d
                        AND issue_type='DUPLICATE_SUPPRESSED' {run_filter}
                        """
                    ),
                    params,
                ).scalar_one()
            )

        cov = {
            "frames_seen": frames_seen,
            "silver_written": int(
                conn.execute(
                    text(
                        """
                        SELECT
                          (SELECT count(*) FROM mkt.quote_snapshot WHERE session_date=:d) +
                          (SELECT count(*) FROM flow.foreign_snapshot WHERE session_date=:d) +
                          (SELECT count(*) FROM mkt.index_snapshot WHERE session_date=:d) +
                          (SELECT count(*) FROM deriv.future_snapshot WHERE session_date=:d)
                        """
                    ),
                    {"d": d},
                ).scalar_one()
            ),
            "malformed_decode": int(
                stats.get(
                    "malformed_decode",
                    conn.execute(
                        text(
                            f"""
                            SELECT coalesce(sum( (details->>'count')::int ), count(*))
                            FROM ops.dq_issue
                            WHERE session_date=:d AND issue_type='MALFORMED' {run_filter}
                            """
                        ),
                        params,
                    ).scalar_one()
                    or 0,
                )
            ),
            "stale_regress": int(
                stats.get(
                    "stale_regress",
                    conn.execute(
                        text(
                            f"""
                            SELECT coalesce(sum( (details->>'count')::int ),0)
                            FROM ops.dq_issue
                            WHERE session_date=:d AND issue_type='STALE_REGRESS' {run_filter}
                            """
                        ),
                        params,
                    ).scalar_one(),
                )
            ),
            "suppressed_identical": int(
                stats.get(
                    "suppressed_identical",
                    conn.execute(
                        text(
                            f"""
                            SELECT coalesce(sum( (details->>'suppressed')::int ),0)
                            FROM ops.dq_issue WHERE session_date=:d
                            AND issue_type='DUPLICATE_SUPPRESSED' {run_filter}
                            """
                        ),
                        params,
                    ).scalar_one(),
                )
            ),
        }

    ms = [float(x) for x in lat if x is not None]
    duplicates = []
    for r in dup_rows:
        det = r["details"] if isinstance(r["details"], dict) else json.loads(r["details"] or "{}")
        ratio = float(det.get("ratio") or 0)
        duplicates.append(
            {
                "symbol": r["symbol"],
                "suppressed": int(det.get("suppressed") or 0),
                "total": int(det.get("total") or 0),
                "ratio": ratio,
                "severity": "WARN" if ratio > 0.95 else "INFO",
            }
        )

    return {
        "session_date": session_date,
        "run_id": latest or run_id or f"REPORT-{session_date}",
        "coverage": cov,
        "latency": {
            "n": len(ms),
            "p50_ms": _percentile(ms, 0.50),
            "p95_ms": _percentile(ms, 0.95),
            "p99_ms": _percentile(ms, 0.99),
        },
        "issues": [
            {"issue_type": r["issue_type"], "severity": r["severity"], "count": int(r["c"])}
            for r in issue_rows
        ],
        "duplicates": duplicates,
    }


def write_report(session_date: str, out_dir: Path | None = None) -> Path:
    settings = get_settings()
    out = out_dir or Path(settings.dq_report_dir)
    out.mkdir(parents=True, exist_ok=True)
    report = build_report(session_date)
    json_path = out / f"{session_date}.json"
    md_path = out / f"{session_date}.md"
    json_path.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    lines = [
        f"# DQ Report {session_date}",
        "",
        f"run_id: `{report['run_id']}`",
        "",
        "## Coverage",
        "",
        "```json",
        json.dumps(report["coverage"], indent=2),
        "```",
        "",
        "## Latency (ts_source=EXCHANGE)",
        "",
        "```json",
        json.dumps(report["latency"], indent=2),
        "```",
        "",
        "## Issues",
        "",
        "```json",
        json.dumps(report["issues"], indent=2),
        "```",
        "",
        "## Duplicates",
        "",
        "```json",
        json.dumps(report["duplicates"], indent=2),
        "```",
        "",
    ]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return md_path


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="undercurrent-dq-report")
    p.add_argument("--date", required=True)
    p.add_argument("--out-dir", default=None)
    args = p.parse_args(argv)
    path = write_report(args.date, Path(args.out_dir) if args.out_dir else None)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
