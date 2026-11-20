"""GET /v1/dq/{date} — same payload shape as reports/dq/<date>.json (CLI build_report)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.dq.report import build_report

router = APIRouter(tags=["dq"])


@router.get("/dq/{session_date}")
def dq_day(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    # conn kept for dependency/auth consistency; build_report opens its own engine
    _ = conn
    report = build_report(session_date.isoformat())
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
    return wrap(
        report,
        data_as_of=None,
        mode="REPLAY",
        source="NEO",
        quality="OK",
    )
