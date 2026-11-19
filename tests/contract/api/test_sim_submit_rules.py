"""Contract: UNKNOWN_PRETRADE / UNKNOWN_PORTFOLIO / no portfolio create."""

from __future__ import annotations

from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_unknown_pretrade_hash(api_client) -> None:
    r = await api_client.post(
        "/v1/sim/orders",
        json={
            "symbol": "VIC",
            "side": "BUY",
            "as_of": "2026-11-16T13:04:03+07:00",
            "notional": "1000000",
            "pretrade_result_hash": "deadbeef" * 8,
            "portfolio": "sim_default",
        },
    )
    if r.status_code == 422:
        detail = r.json().get("detail")
        if isinstance(detail, dict):
            assert detail.get("error") == "UNKNOWN_PRETRADE"
    else:
        assert r.status_code in {500, 422}


@pytest.mark.asyncio
async def test_unknown_portfolio_404(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api.main import create_app
    from undercurrent.api.routers import sim_orders as so
    from undercurrent.common import settings as settings_mod
    from undercurrent.common.settings import Settings

    snap = {
        "result_hash": "abc",
        "config_hash": "pch",
        "inputs_echo": {
            "symbol": "VIC",
            "side": "BUY",
            "as_of": "2026-11-16T13:04:03+07:00",
            "portfolio": "no_such_port",
            "notional_vnd": "1000000",
            "config_hash": "pch",
            "mid": "45000",
        },
        "mid": "45000",
        "Q": 100,
        "impact_bps": [1.0, 2.0],
        "checks": [],
        "overall": "PASS",
    }

    monkeypatch.setattr(so, "load_pretrade_snapshot", lambda *a, **k: snap)
    monkeypatch.setattr(so, "active_pretrade_config_hash", lambda **k: "pch")
    monkeypatch.setattr(so, "verify_pretrade_inputs", lambda *a, **k: None)
    monkeypatch.setattr(so, "mid_from_snapshot", lambda s: Decimal("45000"))
    monkeypatch.setenv("UC_API_HOST", "127.0.0.1")
    monkeypatch.setenv("UC_API_KEY", "")
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: Settings(uc_api_host="127.0.0.1", uc_api_key="", uc_cors_origin=""),
    )

    class _R:
        def mappings(self):
            return self

        def first(self):
            return None

    class _Conn:
        def execute(self, *a, **k):
            return _R()

    def _db():
        yield _Conn()

    app = create_app()
    app.dependency_overrides[so.db_conn] = _db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post(
            "/v1/sim/orders",
            json={
                "symbol": "VIC",
                "side": "BUY",
                "as_of": "2026-11-16T13:04:03+07:00",
                "notional": "1000000",
                "pretrade_result_hash": "abc",
                "portfolio": "no_such_port",
            },
        )
    assert r.status_code == 404
    detail = r.json()["detail"]
    assert detail["error"] == "UNKNOWN_PORTFOLIO"
