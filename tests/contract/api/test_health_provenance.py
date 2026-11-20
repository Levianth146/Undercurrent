"""Contract: GET /v1/health exposes neo/ssi/dq provenance fields."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_health_provenance_fields(api_client) -> None:
    r = await api_client.get("/v1/health")
    assert r.status_code == 200, r.text
    body = r.json()
    data = body.get("data") or {}
    assert "db_ok" in data
    assert "neo" in data and isinstance(data["neo"], dict)
    assert "ssi" in data and isinstance(data["ssi"], dict)
    for k in (
        "last_frame_ts",
        "frames_today",
        "disconnects_during_cont",
        "feed_gap_bars",
        "token_renewals_today",
    ):
        assert k in data["neo"]
    assert "last_daily_bar_date" in data["ssi"]
    assert "missing_vs_calendar" in data["ssi"]
    assert "dq_status" in data
    assert "engine_config_hash" in data or body.get("engine_config_hash")
    assert "latest_complete_session" in data or "latest_complete_session_date" in data
