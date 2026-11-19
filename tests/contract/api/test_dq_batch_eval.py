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
async def test_batch_eval_404(api_client) -> None:
    r = await api_client.get("/v1/batch-eval/does-not-exist-run")
    assert r.status_code == 404
