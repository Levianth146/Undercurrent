"""GET /v1/dq/{date} — same payload shape as reports/dq/<date>.json (CLI build_report)."""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.dq.report import build_report

router = APIRouter(tags=["dq"])

_REPORT_DIR = Path("reports/dq")


@lru_cache(maxsize=64)
def _load_dq_report(session_iso: str) -> dict[str, Any]:
    """Prefer published reports/dq/<date>.json (fast); else build_report."""
    path = _REPORT_DIR / f"{session_iso}.json"
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
        except (OSError, json.JSONDecodeError):
            pass
    return build_report(session_iso)


@router.get("/dq/trend")
def dq_trend(
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    """Cross-session DQ trend: latency p50/p95, frames, disconnects."""
    _ = conn
    points: list[dict[str, Any]] = []
    if _REPORT_DIR.is_dir():
        for path in sorted(_REPORT_DIR.glob("*.json")):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(raw, dict):
                continue
            lat = raw.get("latency") or {}
            cov = raw.get("coverage") or {}
            feed = raw.get("feed_reliability") or {}
            disc = feed.get("disconnects_during_cont")
            if disc is None and isinstance(feed.get("disconnects"), list):
                disc = len(feed["disconnects"])
            points.append(
                {
                    "session_date": raw.get("session_date") or path.stem,
                    "p50_ms": lat.get("p50_ms"),
                    "p95_ms": lat.get("p95_ms"),
                    "frames": cov.get("frames_seen") or cov.get("frames"),
                    "disconnects": disc if disc is not None else 0,
                }
            )
    return wrap(
        {"points": points},
        data_as_of=None,
        mode="REPLAY",
        source="NEO",
        quality="OK" if points else "NO_DATA",
    )


@router.get("/dq/{session_date}")
def dq_day(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    # conn kept for dependency/auth consistency; report uses published JSON or engine
    _ = conn
    report = dict(_load_dq_report(session_date.isoformat()))
    cov = report.get("coverage") or {}
    frames = int(cov.get("frames_seen") or 0)
    issues = report.get("issues") or []
    if frames <= 0 and not issues:
        return wrap(
            report,
            data_as_of=None,
            mode="REPLAY",
            source="NEO",
            quality="NO_DATA",
        )
    feed = report.get("feed_reliability") or {}
    renewals = feed.get("token_renewals")
    if isinstance(renewals, list):
        report = {**report, "token_renewals": len(renewals)}
    elif renewals is None:
        report = {**report, "token_renewals": 0}
    else:
        report = {**report, "token_renewals": int(renewals)}

    # Charts: latency from silver EXCHANGE frames (index; quote has exchange_ts=recv);
    # frames/min from quote silver (sparse minutes → gaps at pre-open / lunch).
    from sqlalchemy import text

    hist_rows = conn.execute(
        text(
            """
            SELECT width_bucket(
                     extract(epoch from (recv_ts - exchange_ts)) * 1000,
                     0, 2000, 20
                   ) AS bucket,
                   COUNT(*)::int AS n
            FROM mkt.index_snapshot
            WHERE session_date = :d
              AND ts_source = 'EXCHANGE'
              AND recv_ts IS DISTINCT FROM exchange_ts
              AND extract(epoch from (recv_ts - exchange_ts)) * 1000 BETWEEN 0 AND 2000
            GROUP BY 1
            ORDER BY 1
            """
        ),
        {"d": session_date},
    ).mappings().all()
    # Emit bins covering observed range (pad one empty bin each side); skip long empty tail
    bucket_n = {int(r["bucket"]): int(r["n"]) for r in hist_rows if r["bucket"] is not None}
    if bucket_n:
        lo_b = max(1, min(bucket_n) - 1)
        hi_b = min(20, max(bucket_n) + 1)
    else:
        lo_b, hi_b = 1, 10
    latency_histogram = [
        {
            "bucket": b,
            "lo_ms": (b - 1) * 100,
            "hi_ms": b * 100,
            "n": bucket_n.get(b, 0),
        }
        for b in range(lo_b, hi_b + 1)
    ]
    fpm_rows = conn.execute(
        text(
            """
            SELECT date_trunc('minute', exchange_ts AT TIME ZONE 'Asia/Ho_Chi_Minh') AS t,
                   COUNT(*)::int AS n
            FROM mkt.quote_snapshot
            WHERE session_date = :d
            GROUP BY 1
            ORDER BY 1
            """
        ),
        {"d": session_date},
    ).mappings().all()
    # Sparse points only (no zero-fill across 08:00–09:00 / 11:30–13:00)
    fpm = [{"ts": r["t"], "n": int(r["n"])} for r in fpm_rows]
    if len(fpm) > 240:
        step = max(1, len(fpm) // 240)
        fpm = fpm[::step][:240]
    # Per-symbol table: frames, share %, STALE_REGRESS, first/last frame,
    # first foreign, median latency, compact frames/min sparkline.
    from collections import defaultdict

    per: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "symbol": "",
            "frames": 0,
            "share_pct": 0.0,
            "stale_regress": 0,
            "first_frame_ts": None,
            "last_frame_ts": None,
            "first_foreign_ts": None,
            "median_latency_ms": None,
            "fpm": [],
        }
    )
    for drow in report.get("duplicates") or []:
        sym = str(drow.get("symbol") or "")
        if not sym:
            continue
        per[sym]["symbol"] = sym
        per[sym]["frames"] = int(drow.get("total") or 0)
    issue_rows = conn.execute(
        text(
            """
            SELECT symbol, issue_type,
                   coalesce((details->>'count')::int, 1) AS n,
                   details
            FROM ops.dq_issue
            WHERE session_date = :d
              AND issue_type IN ('STALE_REGRESS', 'FOREIGN_SEED_LATE')
            """
        ),
        {"d": session_date},
    ).mappings().all()
    for r in issue_rows:
        sym = str(r["symbol"] or "")
        if not sym:
            continue
        per[sym]["symbol"] = sym
        if r["issue_type"] == "STALE_REGRESS":
            per[sym]["stale_regress"] = int(r["n"] or 0)
        elif r["issue_type"] == "FOREIGN_SEED_LATE":
            det = r["details"]
            if isinstance(det, str):
                try:
                    det = json.loads(det)
                except json.JSONDecodeError:
                    det = {}
            if isinstance(det, dict):
                per[sym]["first_foreign_ts"] = det.get("first_ts") or det.get("first_foreign_ts")
    # Quote frames: first/last + median latency (only when exchange_ts ≠ recv —
    # equities use RECV as exchange_ts per NEO_FIELDS §5 → median is null / "—").
    qstats = conn.execute(
        text(
            """
            SELECT symbol,
                   COUNT(*)::int AS n,
                   min(exchange_ts) AS first_ts,
                   max(exchange_ts) AS last_ts,
                   count(*) FILTER (
                     WHERE ts_source = 'EXCHANGE'
                       AND recv_ts IS DISTINCT FROM exchange_ts
                   )::int AS n_exchange,
                   percentile_cont(0.5) WITHIN GROUP (
                     ORDER BY extract(epoch from (recv_ts - exchange_ts)) * 1000
                   ) FILTER (
                     WHERE ts_source = 'EXCHANGE'
                       AND recv_ts IS DISTINCT FROM exchange_ts
                       AND extract(epoch from (recv_ts - exchange_ts)) * 1000
                           BETWEEN 0 AND 60000
                   ) AS med_ms
            FROM mkt.quote_snapshot
            WHERE session_date = :d
            GROUP BY symbol
            """
        ),
        {"d": session_date},
    ).mappings().all()
    session_first = None
    session_last = None
    for r in qstats:
        sym = str(r["symbol"] or "")
        if not sym:
            continue
        per[sym]["symbol"] = sym
        n = int(r["n"] or 0)
        if not per[sym]["frames"]:
            per[sym]["frames"] = n
        per[sym]["first_frame_ts"] = r["first_ts"]
        per[sym]["last_frame_ts"] = r["last_ts"]
        # No real exchange clock → null ("—" in UI). Never emit a fake 0 ms.
        n_ex = int(r["n_exchange"] or 0)
        if n_ex > 0 and r["med_ms"] is not None:
            per[sym]["median_latency_ms"] = float(r["med_ms"])
        else:
            per[sym]["median_latency_ms"] = None
        if r["first_ts"] is not None and (
            session_first is None or r["first_ts"] < session_first
        ):
            session_first = r["first_ts"]
        if r["last_ts"] is not None and (
            session_last is None or r["last_ts"] > session_last
        ):
            session_last = r["last_ts"]
    # Compact per-symbol frames/min sparkline (≤48 bins). Limit to symbols
    # already in `per` and downsample minutes in SQL via ntile buckets.
    if per:
        spark_rows = conn.execute(
            text(
                """
                WITH mins AS (
                  SELECT symbol,
                         date_trunc(
                           'minute',
                           exchange_ts AT TIME ZONE 'Asia/Ho_Chi_Minh'
                         ) AS t,
                         COUNT(*)::int AS n
                  FROM mkt.quote_snapshot
                  WHERE session_date = :d
                    AND symbol = ANY(:syms)
                  GROUP BY 1, 2
                ),
                ranked AS (
                  SELECT symbol, n,
                         ntile(48) OVER (PARTITION BY symbol ORDER BY t) AS bucket
                  FROM mins
                )
                SELECT symbol, bucket, SUM(n)::int AS n
                FROM ranked
                GROUP BY 1, 2
                ORDER BY 1, 2
                """
            ),
            {"d": session_date, "syms": list(per.keys())},
        ).mappings().all()
        spark_acc: dict[str, list[int]] = defaultdict(list)
        for r in spark_rows:
            sym = str(r["symbol"] or "")
            if not sym:
                continue
            spark_acc[sym].append(int(r["n"] or 0))
        for sym, vals in spark_acc.items():
            per[sym]["fpm"] = vals[:48]
    if not any(v.get("first_foreign_ts") for v in per.values()):
        frows = conn.execute(
            text(
                """
                SELECT symbol, min(exchange_ts) AS t
                FROM flow.foreign_snapshot
                WHERE session_date = :d
                GROUP BY symbol
                """
            ),
            {"d": session_date},
        ).mappings().all()
        for r in frows:
            sym = str(r["symbol"] or "")
            if not sym:
                continue
            per[sym]["symbol"] = sym
            per[sym]["first_foreign_ts"] = r["t"]
    total_frames = sum(int(v.get("frames") or 0) for v in per.values()) or 1
    for v in per.values():
        v["share_pct"] = round(100.0 * int(v.get("frames") or 0) / total_frames, 2)
    per_symbol = sorted(
        per.values(), key=lambda x: (-int(x.get("frames") or 0), str(x["symbol"]))
    )
    feed = report.get("feed_reliability") or {}
    gaps = feed.get("feed_gap_bars")
    if gaps is None:
        gaps = feed.get("total_gap_seconds")
    report = {
        **report,
        "latency_histogram": latency_histogram,
        "frames_per_minute": fpm,
        "per_symbol": per_symbol,
        "kpi": {
            "frames": int(cov.get("frames_seen") or cov.get("frames") or 0),
            "p50_ms": (report.get("latency") or {}).get("p50_ms"),
            "p95_ms": (report.get("latency") or {}).get("p95_ms"),
            "p99_ms": (report.get("latency") or {}).get("p99_ms"),
            "disconnects": feed.get("disconnects_during_cont")
            if feed.get("disconnects_during_cont") is not None
            else (len(feed["disconnects"]) if isinstance(feed.get("disconnects"), list) else 0),
            "feed_gaps": gaps if gaps is not None else 0,
            "token_renewals": report.get("token_renewals") or 0,
            "first_frame_ts": session_first,
            "last_frame_ts": session_last,
        },
        "quality": report.get("quality") or "OK",
    }
    return wrap(
        report,
        data_as_of=None,
        mode="REPLAY",
        source="NEO",
        quality="OK",
    )
