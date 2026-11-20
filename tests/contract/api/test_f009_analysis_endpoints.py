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
async def test_dq_trend_and_per_symbol(api_client) -> None:
    tr = await api_client.get("/v1/dq/trend")
    assert tr.status_code == 200, tr.text
    assert "points" in (tr.json().get("data") or {})

    day = await api_client.get("/v1/dq/2026-11-19")
    assert day.status_code == 200, day.text
    data = day.json().get("data") or {}
    assert "per_symbol" in data
    assert isinstance(data["per_symbol"], list)
