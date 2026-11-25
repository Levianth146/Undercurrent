"""GET /v1/orders/{id}/lifecycle — assemble existing rows; never fabricate."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_order_42_lifecycle_six_steps(api_client) -> None:
    meta = await api_client.get("/v1/sim/orders/42")
    if meta.status_code == 404:
        pytest.skip("order 42 not in DB")

    r = await api_client.get("/v1/orders/42/lifecycle")
    assert r.status_code == 200, r.text
    body = r.json()
    data = body.get("data") or {}
    assert data.get("order_id") == 42
    assert data.get("symbol") == "VIC"
    assert data.get("config_hash")
    steps = data.get("steps") or []
    assert [s["id"] for s in steps] == [
        "pretrade",
        "order",
        "fill",
        "tca",
        "position",
        "risk",
    ]
    by_id = {s["id"]: s for s in steps}
    assert by_id["pretrade"]["status"] == "ok"
    assert by_id["order"]["status"] == "ok"
    assert by_id["fill"]["status"] == "ok"
    assert by_id["fill"]["summary"]["fills_count"] >= 1
    assert by_id["tca"]["status"] == "ok"
    tca_hash = (by_id["tca"]["summary"] or {}).get("tca_hash") or ""
    assert tca_hash.startswith("47962656")
    # Missing steps must be explicit — never invented numbers
    for s in steps:
        assert s["status"] in ("ok", "missing")
        if s["status"] == "missing":
            assert s.get("summary") in (None, {})
            assert "chưa có" in (s.get("label_vi") or "").lower() or s.get("empty")


@pytest.mark.asyncio
async def test_order_43_lifecycle_tca_hash(api_client) -> None:
    meta = await api_client.get("/v1/sim/orders/43")
    if meta.status_code == 404:
        pytest.skip("order 43 not in DB")

    r = await api_client.get("/v1/orders/43/lifecycle")
    assert r.status_code == 200, r.text
    steps = {s["id"]: s for s in (r.json().get("data") or {}).get("steps") or []}
    assert steps["tca"]["status"] == "ok"
    th = (steps["tca"]["summary"] or {}).get("tca_hash") or ""
    assert th.startswith("3c932304")


@pytest.mark.asyncio
async def test_lifecycle_unknown_order_404(api_client) -> None:
    r = await api_client.get("/v1/orders/999999999/lifecycle")
    assert r.status_code == 404
