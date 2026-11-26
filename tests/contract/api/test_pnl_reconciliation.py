"""Σ symbol P&L (+ fees already in formula) == ΔNAV — per day and at a clock slot.

Write FIRST; fix portfolio analysis until green.
"""

from __future__ import annotations

from decimal import Decimal

import pytest


def _sym_sum(entry: dict) -> Decimal:
    return sum(
        (Decimal(str(s.get("pnl_vnd") or 0)) for s in entry.get("by_symbol") or []),
        Decimal(0),
    )


@pytest.mark.asyncio
async def test_pnl_identity_eod_and_slot_2026_11_19(api_client) -> None:
    """2026-11-19: NAV fell; VIC day P&L must stay negative (not +503 tr / +1 tỷ)."""
    r = await api_client.get(
        "/v1/portfolio/sim_default/analysis", params={"date": "2026-11-19"}
    )
    assert r.status_code == 200, r.text
    daily = (r.json().get("data") or {}).get("daily_pnl") or []
    eod = next((e for e in daily if e.get("session_date") == "2026-11-19"), None)
    assert eod is not None
    day = Decimal(str(eod["day_pnl_vnd"]))
    assert day < 0, f"NAV fell on 19 → day_pnl must be < 0, got {day}"
    assert abs(_sym_sum(eod) - day) < Decimal("1e6"), (
        f"EOD Σ symbol {_sym_sum(eod)} ≠ day_pnl {day}"
    )
    vic = next(
        (s for s in eod.get("by_symbol") or [] if s.get("symbol") == "VIC"), None
    )
    assert vic is not None
    vic_pnl = Decimal(str(vic["pnl_vnd"]))
    assert vic_pnl < 0, f"VIC must not flip positive; got {vic_pnl}"
    # ~−340 tr order of magnitude (full-day buy drag)
    assert vic_pnl < Decimal("-1e8")

    r2 = await api_client.get(
        "/v1/portfolio/sim_default/analysis",
        params={"date": "2026-11-19", "at": "14:25"},
    )
    assert r2.status_code == 200, r2.text
    daily2 = (r2.json().get("data") or {}).get("daily_pnl") or []
    slot = next((e for e in daily2 if e.get("session_date") == "2026-11-19"), None)
    assert slot is not None
    day_s = Decimal(str(slot["day_pnl_vnd"]))
    assert abs(_sym_sum(slot) - day_s) < Decimal("5e6"), (
        f"slot 14:25 Σ symbol {_sym_sum(slot)} ≠ day_pnl {day_s}"
    )
    # Slot day P&L is NAV_14:25 − NAV_18; still a drop vs prior close
    assert day_s < 0


@pytest.mark.asyncio
async def test_pnl_identity_sessions_16_to_23(api_client) -> None:
    r = await api_client.get(
        "/v1/portfolio/sim_default/analysis", params={"date": "2026-11-23"}
    )
    assert r.status_code == 200, r.text
    daily = (r.json().get("data") or {}).get("daily_pnl") or []
    checked = 0
    for e in daily:
        if e.get("day_pnl_vnd") is None:
            continue
        day = Decimal(str(e["day_pnl_vnd"]))
        assert abs(_sym_sum(e) - day) < Decimal("5e6"), (
            f"{e.get('session_date')}: Σ {_sym_sum(e)} ≠ {day}"
        )
        checked += 1
    assert checked >= 3
