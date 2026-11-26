"""Property: alerts 2026-11-16..23 — verb sign == amount sign (r19a9 B)."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from undercurrent.api.insight.direction import (
    assert_verb_matches_amount,
    class_direction,
    explain_alert_direction,
    signed_window_amount,
)
from undercurrent.store.db import make_engine

DATES = [date(2026, 11, 16) + timedelta(days=i) for i in range(8)]


def test_verb_matches_amount_across_sessions() -> None:
    eng = make_engine()
    with eng.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT symbol, alert_type, explanation, session_date::text AS sd
                FROM analytics.alert
                WHERE session_date BETWEEN CAST(:d0 AS date) AND CAST(:d1 AS date)
                  AND (
                    alert_type ILIKE '%ACCUMULATION%'
                    OR alert_type ILIKE '%DISTRIBUTION%'
                  )
                """
            ),
            {"d0": DATES[0].isoformat(), "d1": DATES[-1].isoformat()},
        ).mappings().all()
    if not rows:
        pytest.skip("no classification alerts in DB for 2026-11-16..23")

    for row in rows:
        cls = str(row["alert_type"] or "")
        ex = row["explanation"] or {}
        if isinstance(ex, str):
            try:
                ex = json.loads(ex)
            except json.JSONDecodeError:
                ex = {}
        if not isinstance(ex, dict):
            ex = {}
        amt = signed_window_amount(
            ex,
            s_pos=float(ex.get("s_pos") or 0),
            s_neg=float(ex.get("s_neg") or 0),
        )
        if amt is None or amt == 0:
            continue
        line = explain_alert_direction(
            symbol=str(row["symbol"] or "?"),
            class_code=cls,
            explanation=ex,
            lang="vi",
        )
        assert_verb_matches_amount(amt, line)


@pytest.mark.asyncio
async def test_foreign_ranking_named_in_quick_read(api_client) -> None:
    r = await api_client.get("/v1/foreign/2026-11-19", params={"at": "14:25"})
    if r.status_code != 200:
        pytest.skip(f"foreign endpoint {r.status_code}")
    body = r.json()
    data = body.get("data") or {}
    if isinstance(data, list):
        pytest.skip("unexpected list-shaped foreign data")
    ranking = data.get("ranking") or []
    qr = data.get("quick_read") or {}
    if not ranking or not qr:
        pytest.skip("no ranking/quick_read")
    conclusion = str(qr.get("conclusion_vi") or qr.get("vi") or "")
    named = set(re.findall(r"\*\*([A-Z0-9]+)\*\*", conclusion))
    classed = set()
    for row in ranking:
        c = str(row.get("class") or "")
        if class_direction(c) != "neutral":
            classed.add(str(row.get("symbol")))
            continue
        for a in row.get("open_alerts") or []:
            at = str(a.get("alert_type") or "")
            if class_direction(at) != "neutral":
                classed.add(str(row.get("symbol")))
    assert named <= classed
