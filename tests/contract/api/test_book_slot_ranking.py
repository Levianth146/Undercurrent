"""Contract: GET /v1/book/{date}?at= ranking matches reports/book JSON slots."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURE_DAY = "2026-11-16"
REPORT = Path("reports/book") / f"{FIXTURE_DAY}.json"


@pytest.mark.asyncio
async def test_book_slot_ranking_matches_report(api_client) -> None:
    if not REPORT.is_file():
        pytest.skip("book report missing")
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    slot = "10:30"
    expected = report.get("rankings", {}).get(slot, [])
    r = await api_client.get(f"/v1/book/{FIXTURE_DAY}", params={"at": slot})
    assert r.status_code == 200, r.text
    payload = r.json()
    if payload.get("quality") == "NO_DATA":
        pytest.skip("no book run for fixture day")
    ranking = (payload.get("data") or {}).get("ranking") or []
    # Same ordering: compare symbol+side(+severity) sequences when both non-empty
    if not expected and not ranking:
        return
    exp_keys = [(x.get("symbol"), x.get("side"), x.get("severity")) for x in expected]
    got_keys = [(x.get("symbol"), x.get("side"), x.get("severity")) for x in ranking]
    assert got_keys == exp_keys
