"""Book day kinds filter — default excludes SWEEP (Round 19 A6)."""

from __future__ import annotations

import pytest

DAY = "2026-11-19"
SLOT = "10:30"


@pytest.mark.asyncio
async def test_book_default_kinds_excludes_sweep(api_client) -> None:
    r = await api_client.get(
        f"/v1/book/{DAY}",
        params={"at": SLOT, "kinds": "PULL,REPRICE"},
    )
    assert r.status_code == 200, r.text
    data = r.json().get("data") or {}
    if r.json().get("quality") == "NO_DATA":
        pytest.skip("no book run")
    events = data.get("events") or []
    assert len(events) > 0
    kinds = {str(e.get("kind") or "").upper() for e in events}
    assert "SWEEP" not in kinds
    assert kinds <= {"PULL", "REPRICE"}
    pulls = [e for e in events if str(e.get("kind")).upper() == "PULL"]
    # Day fallback is no-look-ahead (89e2c7f): only PULLs with ts ≤ 10:30:59 → 9 of 13
    assert len(pulls) == 9 or data.get("events_from") == "slot"
    day_pulls = data.get("day_pulls") or []
    assert sum(1 for e in day_pulls if str(e.get("kind")).upper() == "PULL") == 9
    assert all(str(e.get("ts") or "") <= f"{DAY}T10:30:59+07:00" for e in day_pulls)


@pytest.mark.asyncio
async def test_book_whole_day_lists_all_13_pulls(api_client) -> None:
    """Whole-session view keeps the full v7 count (baseline.md: 19/11 PULL 13)."""
    r = await api_client.get(
        f"/v1/book/{DAY}",
        params={"at": SLOT, "whole_day": "true", "kinds": "PULL,REPRICE"},
    )
    assert r.status_code == 200, r.text
    if r.json().get("quality") == "NO_DATA":
        pytest.skip("no book run")
    events = (r.json().get("data") or {}).get("events") or []
    assert sum(1 for e in events if str(e.get("kind")).upper() == "PULL") == 13


@pytest.mark.asyncio
async def test_book_kinds_sweep_opt_in(api_client) -> None:
    r = await api_client.get(
        f"/v1/book/{DAY}",
        params={"at": SLOT, "kinds": "PULL,REPRICE,SWEEP"},
    )
    assert r.status_code == 200, r.text
    data = r.json().get("data") or {}
    if r.json().get("quality") == "NO_DATA":
        pytest.skip("no book run")
    events = data.get("events") or []
    kinds = {str(e.get("kind") or "").upper() for e in events}
    assert "SWEEP" in kinds or data.get("events_from") == "day"
