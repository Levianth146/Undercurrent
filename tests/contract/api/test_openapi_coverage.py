"""OpenAPI path catalogue vs committed YAML."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml


@pytest.mark.asyncio
async def test_openapi_has_v1_and_no_forbidden(api_client) -> None:
    r = await api_client.get("/openapi.json")
    assert r.status_code == 200
    doc = r.json()
    paths = doc.get("paths") or {}
    assert any(p.startswith("/v1/") for p in paths)
    joined = " ".join(paths)
    assert "/ws" not in joined
    assert "/recon" not in joined
    assert "portfolio_reset" not in joined


def test_committed_openapi_lists_core_paths() -> None:
    p = Path("specs/008-read-api/contracts/openapi.yaml")
    if not p.is_file():
        pytest.skip("spec contracts not present")
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    paths = doc.get("paths") or {}
    for need in (
        "/v1/health",
        "/v1/sessions",
        "/v1/foreign/{date}",
        "/v1/pretrade",
        "/v1/sim/orders",
        "/v1/portfolio/{code}",
    ):
        assert need in paths
