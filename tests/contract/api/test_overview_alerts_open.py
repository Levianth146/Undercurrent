"""Overview alert source: foreign ranking open_alerts non-empty for 2026-11-19 10:30."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_foreign_open_alerts_present_for_overview(api_client) -> None:
    r = await api_client.get("/v1/foreign/2026-11-19", params={"at": "10:30"})
    assert r.status_code == 200, r.text
    payload = r.json()
    if payload.get("quality") == "NO_DATA":
        pytest.skip("no foreign run for fixture day")
    data = payload.get("data")
    # API returns ranking list directly
    ranking = data if isinstance(data, list) else (data or {}).get("ranking") or []
    open_n = sum(len(row.get("open_alerts") or []) for row in ranking if isinstance(row, dict))
    assert open_n >= 1, "expected ≥1 open Module-A alert for Overview feed"
