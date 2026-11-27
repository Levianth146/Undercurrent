"""B2 read-only endpoints: landing facts, symbols, portfolios, session calendar."""

from __future__ import annotations

import re

import pytest


@pytest.mark.asyncio
async def test_landing_proof_facts_come_from_db(api_client) -> None:
    r = await api_client.get("/v1/landing")
    assert r.status_code == 200, r.text
    data = r.json()["data"]

    sess = (await api_client.get("/v1/sessions?limit=500")).json()["data"]
    complete = sorted(s["session_date"] for s in sess if s["complete"])
    assert data["sessions"]["collected"] == len(complete) > 0
    assert data["sessions"]["first"] == complete[0]
    assert data["sessions"]["last"] == complete[-1]

    syms = (await api_client.get("/v1/symbols")).json()["data"]
    assert data["symbols"]["equities"] == len(syms)
    assert data["symbols"]["indices"] >= 1

    alerts = data["alerts_last_session"]
    assert alerts["session_date"] == complete[-1]
    assert isinstance(alerts["A"], int) and isinstance(alerts["B"], int)
    assert alerts["A"] + alerts["B"] > 0

    assert data["last_ingest_at"]
    locks = data["locks"]
    assert locks["total"] > 0
    assert locks["match"] + locks["mismatch"] + locks["unknown"] == locks["total"]
    assert re.fullmatch(r"[0-9a-f]{64}", data["engine_config_hash"])
    assert data["dq"]["session_date"] == complete[-1]
    assert set(data["dq"]["by_severity"]) <= {"INFO", "WARN", "ERROR", "CRITICAL"}


@pytest.mark.asyncio
async def test_landing_endpoint_list_is_read_only_v1(api_client) -> None:
    data = (await api_client.get("/v1/landing")).json()["data"]
    eps = data["endpoints"]
    paths = {e["path"] for e in eps}
    assert {"/v1/health", "/v1/orders/{order_id}/lifecycle", "/v1/landing"} <= paths
    assert all(e["method"] == "GET" and e["path"].startswith("/v1/") for e in eps)
    assert eps == sorted(eps, key=lambda e: e["path"])


@pytest.mark.asyncio
async def test_symbols_are_universe_equities(api_client) -> None:
    r = await api_client.get("/v1/symbols")
    assert r.status_code == 200, r.text
    rows = r.json()["data"]
    syms = [row["symbol"] for row in rows]
    assert syms == sorted(syms)
    assert "VIC" in syms and "VNM" in syms
    assert "VNINDEX" not in syms and "VN30" not in syms
    for row in rows:
        assert row["exchange"] in {"HOSE", "HNX", "UPCOM"}
        assert row["lot_size"] == 100
        assert "name" in row


@pytest.mark.asyncio
async def test_portfolios_list(api_client) -> None:
    r = await api_client.get("/v1/portfolios")
    assert r.status_code == 200, r.text
    codes = [p["code"] for p in r.json()["data"]]
    assert "sim_default" in codes
    assert codes == sorted(codes)
    assert not [c for c in codes if c.lower().startswith(("scratch", "test"))]


@pytest.mark.asyncio
async def test_calendar_sessions_and_holidays(api_client) -> None:
    r = await api_client.get("/v1/calendar")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    sessions = data["data_sessions"]
    assert sessions == sorted(sessions)
    assert "2026-11-16" in sessions and "2026-11-19" in sessions
    # Weekend and the 24/11 holiday never carry data
    assert "2026-11-21" not in sessions
    assert "2026-11-24" in data["holidays"]
    assert "2026-11-24" not in sessions
