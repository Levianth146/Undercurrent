"""DQ + batch-eval contract smoke."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_dq_day(api_client) -> None:
    r = await api_client.get("/v1/dq/2099-01-01")
    assert r.status_code in {200, 500}
    if r.status_code == 200:
        assert r.json()["quality"] in {"OK", "NO_DATA", "DEGRADED"}


@pytest.mark.asyncio
async def test_dq_day_frames_seen_matches_report(api_client) -> None:
    r = await api_client.get("/v1/dq/2026-11-19")
    assert r.status_code == 200
    data = r.json().get("data") or {}
    cov = data.get("coverage") or {}
    # 1_705_529 after the 2026-11-26 full bronze re-sync (post-session _conn/marketSession
    # frames); 1_705_500 before. Latency unchanged.
    assert cov.get("frames_seen") == 1_705_529
    lat = data.get("latency") or {}
    assert round(float(lat["p50_ms"])) == 316
    assert round(float(lat["p95_ms"])) == 437
    assert round(float(lat["p99_ms"])) == 452
    assert int(data.get("token_renewals") or 0) == 4  # 2 before the 2026-11-26 re-sync


@pytest.mark.asyncio
async def test_batch_eval_404(api_client) -> None:
    r = await api_client.get("/v1/batch-eval/does-not-exist-run")
    assert r.status_code == 404
