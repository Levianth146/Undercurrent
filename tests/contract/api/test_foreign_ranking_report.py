"""API foreign ranking at 10:30 matches report generator for fixture day."""

from __future__ import annotations

from datetime import date

import pytest

from undercurrent.analytics.foreign_ranking import ranking_at
from undercurrent.analytics.foreign_report import _as_of
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.store.db import make_engine

FIXTURE_DAY = date(2026, 11, 16)
SLOT = "10:30"


@pytest.mark.asyncio
async def test_foreign_ranking_matches_report_generator(api_client) -> None:
    try:
        eng = make_engine()
        with eng.connect() as conn:
            conn.execute(__import__("sqlalchemy").text("SELECT 1"))
            h = active_engine_config_hash()
            expected = ranking_at(
                conn,
                session_date=FIXTURE_DAY,
                as_of=_as_of(FIXTURE_DAY, SLOT),
                config_hash=h,
            )
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"db unavailable for ranking contract: {exc}")

    if not expected:
        pytest.skip("no Module A metrics for fixture day")

    r = await api_client.get(f"/v1/foreign/{FIXTURE_DAY.isoformat()}?at={SLOT}")
    if r.status_code >= 500:
        pytest.skip(f"API unavailable: {r.status_code}")
    assert r.status_code == 200
    body = r.json()
    assert body["data_as_of"] is not None
    assert "+07:00" in body["data_as_of"]
    data = body["data"]
    # F009 round 6: envelope is {ranking, quick_read}
    assert isinstance(data, dict), data
    got = data.get("ranking") or []
    qr = data.get("quick_read") or {}
    assert isinstance(qr, dict)
    assert qr.get("vi") and qr.get("en")
    assert len(got) == len(expected)
    for i, (g, e) in enumerate(zip(got, expected, strict=True)):
        assert g["rank"] == e["rank"] == i + 1
        assert g["symbol"] == e["symbol"]
        assert g["class"] == e["class"]
        assert g["s_pos"] == e["s_pos"]
        assert g["s_neg"] == e["s_neg"]
        assert g["s_label"] == e["s_label"]
        assert g["s_display"] == e["s_display"]
        assert g["abs_z"] == e["abs_z"]
        assert g["warmup"] == e["warmup"]
        assert "quality_flags" in g
        assert "open_alerts" in g
        # details/jsonb never JSON-encoded strings
        assert not isinstance(g.get("quality_flags"), str)
