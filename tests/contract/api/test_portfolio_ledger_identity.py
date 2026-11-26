"""Cash ledger identity: opening(D) + Σ flows(D) = opening(D+1)."""

from __future__ import annotations

from decimal import Decimal

import pytest


@pytest.mark.asyncio
async def test_opening_plus_flows_equals_next_opening(api_client) -> None:
    r = await api_client.get(
        "/v1/portfolio/sim_default/analysis", params={"date": "2026-11-19"}
    )
    assert r.status_code == 200, r.text
    ledger = (r.json().get("data") or {}).get("cash_ledger") or []
    if not ledger:
        pytest.skip("empty cash ledger")

    by_day: dict[str, list[dict]] = {}
    for e in ledger:
        d = str(e.get("session_date") or "")
        if d:
            by_day.setdefault(d, []).append(e)

    days = sorted(by_day)
    if len(days) < 2:
        pytest.skip("need ≥2 session dates in ledger")

    openings: dict[str, Decimal] = {}
    flows: dict[str, Decimal] = {}
    t2_keys: set[tuple] = set()
    for d, rows in by_day.items():
        flow = Decimal(0)
        open_v: Decimal | None = None
        for e in rows:
            kind = str(e.get("kind") or "")
            if kind == "opening_cash":
                open_v = Decimal(str(e.get("cash_vnd") or 0))
            elif kind == "T+2_pending":
                key = (
                    str(e.get("trade_date") or d),
                    str(e.get("symbol") or ""),
                    str(e.get("side") or ""),
                    int(e.get("qty") or 0),
                )
                assert key not in t2_keys, f"T+2 repeated: {key}"
                t2_keys.add(key)
            else:
                try:
                    flow += Decimal(str(e.get("cash_vnd") or 0))
                except Exception:  # noqa: BLE001
                    pass
        if open_v is not None:
            openings[d] = open_v
            flows[d] = flow

    for i, d in enumerate(days[:-1]):
        nxt = days[i + 1]
        if d not in openings or nxt not in openings:
            continue
        expected = openings[d] + flows.get(d, Decimal(0))
        assert abs(expected - openings[nxt]) < Decimal("1"), (
            f"opening({d})={openings[d]} + flows={flows.get(d)} "
            f"= {expected} ≠ opening({nxt})={openings[nxt]}"
        )


@pytest.mark.asyncio
async def test_opening_16_is_50bn_and_19_follows(api_client) -> None:
    """Sanity on known sample: 16 opening ≈ 50 tỷ when present."""
    r = await api_client.get(
        "/v1/portfolio/sim_default/analysis", params={"date": "2026-11-19"}
    )
    assert r.status_code == 200, r.text
    ledger = (r.json().get("data") or {}).get("cash_ledger") or []
    opens = {
        str(e["session_date"]): Decimal(str(e["cash_vnd"]))
        for e in ledger
        if e.get("kind") == "opening_cash" and e.get("cash_vnd") is not None
    }
    if "2026-11-16" in opens:
        # 50.0 tỷ ± 0.5 tỷ
        assert abs(opens["2026-11-16"] - Decimal("50000000000")) < Decimal("5e8")
    if "2026-11-16" in opens and "2026-11-19" in opens:
        assert opens["2026-11-19"] < opens["2026-11-16"]
