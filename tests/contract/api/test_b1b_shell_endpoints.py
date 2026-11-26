"""B1b read-only shell endpoints: context (today + slot phase), pipeline locks, risk overview."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_context_today_and_slot_phase(api_client) -> None:
    r = await api_client.get("/v1/context?session_date=2026-11-19&at=14:25")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    today = data["today"]
    assert today["code"] in {"PRE_OPEN", "OPEN", "BREAK", "CLOSED", "HOLIDAY", "WEEKEND"}
    assert today["date"]
    # 19/11 14:25 is inside the continuous session on HOSE
    assert data["slot_phase"]["code"] == "CONT"
    assert data["slot_phase"]["at"] == "14:25"


@pytest.mark.asyncio
async def test_context_slot_phase_on_weekend_is_none(api_client) -> None:
    r = await api_client.get("/v1/context?session_date=2026-11-21&at=10:30")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["slot_phase"]["code"] is None


@pytest.mark.asyncio
async def test_pipeline_locks_are_status_rows_not_raw_json(api_client) -> None:
    r = await api_client.get("/v1/pipeline")
    assert r.status_code == 200, r.text
    locks = r.json()["data"]["locks"]
    assert isinstance(locks, list) and locks
    kinds = {row["kind"] for row in locks}
    assert {"config_hash", "module_logic", "bars", "foreign_a", "book_b", "tca"} <= kinds
    for row in locks:
        assert row["status"] in {"match", "mismatch", "unknown"}
        for k in ("expected", "actual"):
            v = row.get(k)
            assert v is None or len(v) <= 16
    cfg = next(row for row in locks if row["kind"] == "config_hash")
    assert cfg["status"] == "match"


@pytest.mark.asyncio
async def test_risk_overview_vic_weight_breach(api_client) -> None:
    r = await api_client.get("/v1/risk/overview?date=2026-11-25&at=10:30")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["limits"]["weight"] == {"warn": 0.2, "reject": 0.3}
    by_sym = {h["symbol"]: h for h in data["weights"]}
    if "VIC" not in by_sym:
        pytest.skip("VIC not held in this DB")
    vic = by_sym["VIC"]
    assert vic["weight"] is not None
    if vic["weight"] >= 0.30:
        assert vic["level"] == "REJECT"
    for h in data["weights"]:
        assert h["level"] in {"OK", "WARN", "REJECT", "UNKNOWN"}
    assert isinstance(data["pretrade_rejects"], list)
    for rj in data["pretrade_rejects"]:
        assert rj["as_of"].startswith("2026-11-25")
        assert rj["as_of"][11:16] <= "10:30"
    held = set(by_sym)
    for a in data["alerts"]:
        assert a["symbol"] in held
        assert a["module"] in {"A", "B"}
    cash = data["cash"]
    for k in ("cash_vnd", "buy_reserve_vnd", "available_vnd"):
        assert k in cash
    assert isinstance(data["settlement"], list)
