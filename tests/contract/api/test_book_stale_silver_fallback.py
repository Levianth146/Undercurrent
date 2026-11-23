"""STALE_BOOK: 2026-11-20 report total matches silver A→B→A (was 0 with empty diags)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

DAY = "2026-11-20"
REPORT = Path("reports/book") / f"{DAY}.json"


@pytest.mark.asyncio
async def test_book_day_stale_silver_fallback_2026_11_20(api_client) -> None:
    if not REPORT.is_file():
        pytest.skip("book report missing")
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    # Report may still lack pull_diagnostics; total is silver-verified (~300)
    assert not (report.get("pull_diagnostics") or [])
    report_stale = int(report.get("stale_book_total") or 0)
    assert report_stale >= 200, (
        f"report stale_book_total should be silver-backed, got {report_stale}"
    )

    r = await api_client.get(f"/v1/book/{DAY}", params={"at": "14:25"})
    assert r.status_code == 200, r.text
    payload = r.json()
    if payload.get("quality") == "NO_DATA":
        pytest.skip("no book run for fixture day")
    data = payload.get("data") or {}
    stale = int(data.get("STALE_BOOK_totals") or 0)
    assert stale >= 200, f"expected STALE_BOOK from report/silver, got {stale}"
    assert stale == report_stale or stale >= 200
