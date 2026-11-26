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
    # sim-execution-v2: forecast band inside the TCA payload (47962656 was the v1 [0,0] payload)
    assert tca_hash.startswith("b6f2d6e1")
    # Missing steps must be explicit — never invented numbers
    for s in steps:
        assert s["status"] in ("ok", "missing")
        if s["status"] == "missing":
            assert s.get("summary") in (None, {})
            assert "chưa có" in (s.get("label_vi") or "").lower() or s.get("empty")
    # Position = this order's own fills, never the pre-existing holding
    pos = by_id["position"]
    assert pos["status"] == "ok"
    assert pos["summary"]["delta_qty"] == by_id["fill"]["summary"]["filled_qty"]
    assert "qty" not in pos["summary"]
    assert by_id["risk"]["module"] == "riskOverview"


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
async def test_order_47_cancelled_downstream_not_applicable(api_client) -> None:
    meta = await api_client.get("/v1/sim/orders/47")
    if meta.status_code == 404:
        pytest.skip("order 47 not in DB")
    if str((meta.json().get("data") or {}).get("status") or "").upper() != "CANCELLED":
        pytest.skip("order 47 not cancelled in this DB")

    r = await api_client.get("/v1/orders/47/lifecycle")
    assert r.status_code == 200, r.text
    data = r.json().get("data") or {}
    assert data.get("session_date") == "2026-11-19"
    steps = {s["id"]: s for s in data.get("steps") or []}
    assert steps["order"]["status"] == "ok"
    for sid in ("fill", "tca", "position", "risk"):
        assert steps[sid]["status"] == "na", sid
        assert steps[sid].get("summary") in (None, {})
        assert "Không áp dụng (lệnh đã hủy)" in steps[sid]["label_vi"]


@pytest.mark.asyncio
async def test_lifecycle_unknown_order_404(api_client) -> None:
    r = await api_client.get("/v1/orders/999999999/lifecycle")
    assert r.status_code == 404
