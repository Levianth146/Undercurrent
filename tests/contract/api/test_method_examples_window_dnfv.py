"""Method example A: window ΣΔNFV must match the alert's CUSUM window (not last-bar)."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_foreign_accum_example_uses_window_dnfv(api_client) -> None:
    r = await api_client.get("/v1/method/examples")
    assert r.status_code == 200, r.text
    fa = (r.json().get("data") or {}).get("foreign_accum")
    if not fa:
        pytest.skip("no foreign_accum example in DB")
    assert fa.get("symbol") != "VPB"
    dnfv = fa.get("dnfv_vnd")
    assert dnfv is not None
    s_pos = float(fa.get("s_pos") or 0)
    # Last-bar ΔNFV for a strong CUSUM is tiny vs window sum; reject 0.07 tỷ with S+≥100
    if s_pos >= 50:
        assert abs(float(dnfv)) >= 0.5e9, (
            f"window ΣΔNFV {dnfv} too small for S+={s_pos} (looks like last-bar)"
        )
    window_min = fa.get("window_min")
    if window_min is not None:
        assert int(window_min) >= 1
