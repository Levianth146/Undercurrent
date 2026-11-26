"""F009 round 10 — portfolio analysis, pretrade cost-curve, DQ trend."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_portfolio_analysis_shape(api_client) -> None:
    r = await api_client.get("/v1/portfolio/sim_default/analysis", params={"date": "2026-11-19"})
    assert r.status_code == 200, r.text
    body = r.json()
    data = body.get("data") or {}
    assert "nav_history" in data
    assert "weight_history" in data
    assert "latest_pnl" in data
    assert "cash_ledger" in data
    assert isinstance(data["cash_ledger"], list)


@pytest.mark.asyncio
async def test_pretrade_cost_curve_shape(api_client) -> None:
    r = await api_client.get(
        "/v1/pretrade/cost-curve",
        params={
            "symbol": "VIC",
            "side": "BUY",
            "as_of": "2026-11-19T10:30:00+07:00",
            "rho": "0.10",
        },
    )
    assert r.status_code == 200, r.text
    data = (r.json().get("data") or {})
    assert "points" in data
    assert "warn_notional_vnd" in data
    assert "reject_notional_vnd" in data
    pts = data["points"]
    if pts:
        assert "impact_bps_lo" in pts[0]
        assert "impact_bps_hi" in pts[0]
        assert "minutes" in pts[0]
        notionals = [float(p["notional_vnd"]) for p in pts]
        assert notionals[0] >= 1e9 * 0.9
        assert notionals[-1] <= 50e9 * 1.1


@pytest.mark.asyncio
async def test_pretrade_cost_surface_shape(api_client) -> None:
    params = {
        "symbol": "VIC",
        "side": "BUY",
        "as_of": "2026-11-19T10:30:00+07:00",
    }
    curve = await api_client.get("/v1/pretrade/cost-curve", params={**params, "rho": "0.10"})
    assert curve.status_code == 200, curve.text
    curve_pts = (curve.json().get("data") or {}).get("points") or []
    if not curve_pts:
        pytest.skip("no L3 book for VIC at fixture as_of")

    r = await api_client.get("/v1/pretrade/cost-surface", params=params)
    assert r.status_code == 200, r.text
    data = r.json().get("data") or {}
    # FORMULAS §C3 UI: Y = time-of-day (impact is ρ-independent)
    tod = data.get("axes", {}).get("tod") or []
    assert len(tod) >= 2, f"expected ToD axis, got {data.get('axes')}"
    cells = data.get("cells") or []
    assert cells, "expected non-empty cells when cost-curve has points"
    assert "tod" in cells[0]
    assert "impact_bps_lo" in cells[0]
    assert len({c["tod"] for c in cells}) >= 2


@pytest.mark.asyncio
async def test_book_terrain_shape(api_client) -> None:
    r = await api_client.get(
        "/v1/book/2026-11-19/terrain",
        params={"symbol": "VIC"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    if body.get("quality") == "NO_DATA":
        pytest.skip("no quote snapshots for VIC on fixture day")
    data = body.get("data") or {}
    assert data.get("level_offsets") == [-3, -2, -1, 1, 2, 3]
    times = data.get("times") or []
    qty = data.get("qty") or []
    assert times and qty
    assert len(qty) == len(times)
    assert len(qty[0]) == 6
    assert isinstance(data.get("markers"), list)


@pytest.mark.asyncio
async def test_dq_trend_and_per_symbol(api_client) -> None:
    tr = await api_client.get("/v1/dq/trend")
    assert tr.status_code == 200, tr.text
    assert "points" in (tr.json().get("data") or {})

    day = await api_client.get("/v1/dq/2026-11-19")
    assert day.status_code == 200, day.text
    data = day.json().get("data") or {}
    assert "per_symbol" in data
    assert isinstance(data["per_symbol"], list)


@pytest.mark.asyncio
async def test_dq_per_symbol_median_latency_equity_null(api_client) -> None:
    """Equities use RECV as exchange_ts → median_latency_ms must be null (UI "—"), not 0."""
    day = await api_client.get("/v1/dq/2026-11-19")
    assert day.status_code == 200, day.text
    rows = (day.json().get("data") or {}).get("per_symbol") or []
    assert rows, "expected per_symbol rows"
    equity = next((r for r in rows if r.get("symbol") == "SSI"), rows[0])
    med = equity.get("median_latency_ms")
    assert med is None, f"expected null median for equity, got {med!r}"
    # Never emit a fake 0 ms for any equity without an exchange clock
    fake_zeros = [
        r.get("symbol")
        for r in rows
        if r.get("median_latency_ms") == 0
        and not str(r.get("symbol") or "").startswith("41")
    ]
    assert not fake_zeros, f"equities with median_latency_ms=0: {fake_zeros}"
