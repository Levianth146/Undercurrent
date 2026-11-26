"""Cash ledger at a clock slot = Σ fills ≤ slot; cash_vnd == −(qty × avg_px) for buys."""

from __future__ import annotations

from decimal import Decimal

import pytest


@pytest.mark.asyncio
async def test_vic_buy_ledger_at_1425_matches_fills(api_client) -> None:
    """2026-11-19 14:25: order 43 → 35.800 cp · ~8,66 tỷ (not the whole 14:25 minute)."""
    r = await api_client.get(
        "/v1/portfolio/sim_default/analysis",
        params={"date": "2026-11-19", "at": "14:25"},
    )
    assert r.status_code == 200, r.text
    ledger = (r.json().get("data") or {}).get("cash_ledger") or []
    buys = [
        e
        for e in ledger
        if e.get("kind") == "buy"
        and str(e.get("symbol") or "") == "VIC"
        and str(e.get("session_date") or "") == "2026-11-19"
    ]
    if not buys:
        pytest.skip("no VIC buy on 2026-11-19 in this env")
    assert len(buys) == 1
    row = buys[0]
    qty = int(row.get("qty") or 0)
    avg = Decimal(str(row.get("avg_px") or 0))
    cash = Decimal(str(row.get("cash_vnd") or 0))
    assert qty == 35_800, f"expected 35800 at 14:25:00, got {qty}"
    expected = -(avg * qty)
    assert abs(cash - expected) < Decimal("1"), f"cash {cash} ≠ −qty×avg {expected}"
    # ~8,66 tỷ
    assert Decimal("8.5e9") < abs(cash) < Decimal("8.8e9"), abs(cash)


@pytest.mark.asyncio
async def test_t2_pending_qty_matches_buy_when_present(api_client) -> None:
    """T+2 pending row qty equals the same-session buy qty × avg identity already checked."""
    r = await api_client.get(
        "/v1/portfolio/sim_default/analysis",
        params={"date": "2026-11-19", "at": "14:25"},
    )
    assert r.status_code == 200, r.text
    ledger = (r.json().get("data") or {}).get("cash_ledger") or []
    buys = {
        (str(e.get("session_date")), str(e.get("symbol"))): e
        for e in ledger
        if e.get("kind") == "buy"
    }
    t2 = [
        e
        for e in ledger
        if e.get("kind") == "T+2_pending"
        and str(e.get("session_date") or "") == "2026-11-19"
    ]
    for e in t2:
        key = (str(e.get("trade_date") or e.get("session_date")), str(e.get("symbol")))
        buy = buys.get(key) or buys.get(("2026-11-19", str(e.get("symbol"))))
        if buy is None:
            continue
        assert int(e.get("qty") or 0) == int(buy.get("qty") or 0)
