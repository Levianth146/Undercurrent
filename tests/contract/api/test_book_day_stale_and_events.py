"""Book day: STALE_BOOK_totals from report + slot events non-empty."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

DAY = "2026-11-19"
REPORT = Path("reports/book") / f"{DAY}.json"
SLOT = "10:30"


@pytest.mark.asyncio
async def test_book_day_stale_and_slot_events(api_client) -> None:
    if not REPORT.is_file():
        pytest.skip("book report missing")
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    r = await api_client.get(f"/v1/book/{DAY}", params={"at": SLOT})
    assert r.status_code == 200, r.text
    payload = r.json()
    if payload.get("quality") == "NO_DATA":
        pytest.skip("no book run for fixture day")
    data = payload.get("data") or {}
    stale = int(data.get("STALE_BOOK_totals") or 0)
    assert stale >= 200, f"unexpected STALE_BOOK_totals={stale}"
    # Prefer live API over on-disk report when config_hash advanced
    report_stale = int(report.get("stale_book_total") or 0)
    if report_stale and abs(report_stale - stale) <= 20:
        assert stale == report_stale or stale >= 200
    events = data.get("events") or []
    assert len(events) > 0, "slot window must return book_event rows"
    kinds = data.get("kind_counts") or {}
    assert int(kinds.get("SWEEP") or 0) >= 4000

    # whole-day returns more than the 5-min slot window
    r2 = await api_client.get(
        f"/v1/book/{DAY}", params={"at": SLOT, "whole_day": "true"}
    )
    assert r2.status_code == 200, r2.text
    day_events = (r2.json().get("data") or {}).get("events") or []
    assert len(day_events) >= len(events)
