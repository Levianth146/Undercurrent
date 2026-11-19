"""Recompute STALE_REGRESS severity from stored counts (no re-ingest)."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.dq.checks.core import _stale_regress_warn_share, stale_regress_severity


def _feed_gap_symbols(conn: Connection, *, session_date: date) -> set[str]:
    rows = conn.execute(
        text(
            """
            SELECT DISTINCT symbol FROM analytics.bar
            WHERE session_date = :d
              AND quality_flags @> ARRAY['FEED_GAP']::text[]
            """
        ),
        {"d": session_date},
    ).fetchall()
    return {str(r[0]).upper() for r in rows if r[0]}


def _symbol_frame_total(conn: Connection, *, session_date: date, symbol: str) -> int:
    """Prefer DUPLICATE_SUPPRESSED.details.total (stockInfo frames for symbol)."""
    row = conn.execute(
        text(
            """
            SELECT details->>'total'
            FROM ops.dq_issue
            WHERE session_date = :d
              AND issue_type = 'DUPLICATE_SUPPRESSED'
              AND symbol = :s
            ORDER BY detected_at DESC NULLS LAST
            LIMIT 1
            """
        ),
        {"d": session_date, "s": symbol},
    ).scalar()
    if row is None:
        return 0
    try:
        return int(row)
    except (TypeError, ValueError):
        return 0


def recompute_stale_regress_severities(
    conn: Connection, *, session_date: date
) -> dict[str, Any]:
    """Update STALE_REGRESS rows in place; return before/after severity counts."""
    warn_share = _stale_regress_warn_share()
    gap_syms = _feed_gap_symbols(conn, session_date=session_date)
    rows = conn.execute(
        text(
            """
            SELECT issue_id, symbol, severity, details
            FROM ops.dq_issue
            WHERE session_date = :d AND issue_type = 'STALE_REGRESS'
            ORDER BY symbol
            """
        ),
        {"d": session_date},
    ).mappings().all()

    before: dict[str, int] = {}
    after: dict[str, int] = {}
    updated = 0
    for r in rows:
        sev_before = str(r["severity"])
        before[sev_before] = before.get(sev_before, 0) + 1
        det = r["details"]
        if isinstance(det, str):
            try:
                det = json.loads(det)
            except json.JSONDecodeError:
                det = {}
        if not isinstance(det, dict):
            det = {}
        count = int(det.get("count") or 0)
        frames = int(det.get("frames_total") or 0)
        if frames <= 0:
            frames = _symbol_frame_total(
                conn, session_date=session_date, symbol=str(r["symbol"] or "")
            )
        share = (count / frames) if frames > 0 else 0.0
        overlaps = str(r["symbol"] or "").upper() in gap_syms
        sev = stale_regress_severity(
            count=count,
            frames_total=frames,
            warn_share=warn_share,
            overlaps_feed_gap=overlaps,
        )
        after[sev] = after.get(sev, 0) + 1
        new_details = {
            **det,
            "count": count,
            "frames_total": frames,
            "share": round(share, 6),
            "warn_share": warn_share,
            "overlaps_feed_gap": overlaps,
        }
        conn.execute(
            text(
                """
                UPDATE ops.dq_issue
                SET severity = :sev,
                    details = CAST(:det AS jsonb)
                WHERE issue_id = :id
                """
            ),
            {
                "sev": sev,
                "det": json.dumps(new_details),
                "id": int(r["issue_id"]),
            },
        )
        updated += 1
    return {
        "session_date": session_date.isoformat(),
        "updated": updated,
        "before": before,
        "after": after,
        "warn_share": warn_share,
        "feed_gap_symbols": sorted(gap_syms),
    }
