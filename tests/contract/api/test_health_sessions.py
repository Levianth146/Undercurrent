"""Contract: health + sessions (may skip if DB down)."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_health_shape(api_client) -> None:
    r = await api_client.get("/v1/health")
    # DB may be down in unit-only env
    assert r.status_code == 200
    body = r.json()
    assert body["disclaimer"].startswith("Công cụ")
    assert "quality" in body
    assert "db_ok" in body["data"]


@pytest.mark.asyncio
async def test_sessions_shape(api_client) -> None:
    r = await api_client.get("/v1/sessions")
    assert r.status_code == 200
    body = r.json()
    assert body["quality"] in {
        "OK",
        "NO_DATA",
        "DEGRADED",
        "FAILED",
        "STALE",
        "PENDING_RERUN",
    }
    assert isinstance(body["data"], list)
    for row in body["data"]:
        assert row.get("quality") in {
            "OK",
            "NO_DATA",
            "DEGRADED",
            "FAILED",
            "STALE",
            "PENDING_RERUN",
        }
        if row.get("quality") in {"FAILED", "PENDING_RERUN", "DEGRADED"}:
            assert row.get("quality_reason")
