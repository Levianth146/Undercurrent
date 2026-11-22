"""Foreign symbol series — full-session 1m pivoted points."""

from __future__ import annotations

from datetime import date, datetime

import pytest

FIXTURE_DAY = date(2026, 11, 19)
SYMBOL = "SSI"


def _parse(ts: object) -> datetime:
    s = str(ts).replace("Z", "+00:00")
    return datetime.fromisoformat(s)


@pytest.mark.asyncio
async def test_foreign_series_ssi_full_session(api_client) -> None:
    r = await api_client.get(f"/v1/foreign/{FIXTURE_DAY.isoformat()}/{SYMBOL}")
    assert r.status_code == 200
    body = r.json()
    data = body.get("data") or {}
    points = data.get("points") if isinstance(data, dict) else data
    assert isinstance(points, list)
    assert len(points) >= 50, f"expected full-session bars, got {len(points)}"
    ts_list = [_parse(p["ts"]) for p in points if p.get("ts")]
    assert ts_list
    span_min = (ts_list[-1] - ts_list[0]).total_seconds() / 60.0
    assert span_min >= 120, f"series only spans {span_min:.0f} min (need ≥2h)"
    has_signal = any(
        p.get("foreign_net") not in (None, 0)
        or (p.get("s_pos") or 0) != 0
        or (p.get("s_neg") or 0) != 0
        for p in points
    )
    assert has_signal, "series values all empty"
    keys = set(points[0].keys())
    assert {"ts", "foreign_net", "s_pos", "s_neg", "alert"} <= keys
