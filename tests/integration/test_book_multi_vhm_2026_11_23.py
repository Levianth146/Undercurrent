"""FORMULAS §B8.4 — VHM ASK multi-level drop @11:17:01; L1 no PULL at 69%."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import yaml

from undercurrent.analytics.book import BookLevel, BookSnapshot
from undercurrent.engine.book_integrity_module import BookIntegrityModule

FIXTURE = Path("tests/fixtures/neo/vhm_multi_pull_2026-11-23.json")


def _load_analytics() -> dict:
    return yaml.safe_load(Path("configs/analytics.yaml").read_text(encoding="utf-8"))


def _row_to_snap(row: dict) -> BookSnapshot:
    bids: list[BookLevel] = []
    asks: list[BookLevel] = []
    for i in (1, 2, 3):
        bp, bq = row.get(f"bid_px_{i}"), row.get(f"bid_qty_{i}")
        ap, aq = row.get(f"ask_px_{i}"), row.get(f"ask_qty_{i}")
        if bp is not None and bq is not None:
            bids.append(BookLevel(float(bp), int(bq)))
        if ap is not None and aq is not None:
            asks.append(BookLevel(float(ap), int(aq)))
    return BookSnapshot(bid=bids, ask=asks)


def test_vhm_multi_level_pull_and_l1_no_pull() -> None:
    assert FIXTURE.is_file()
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    analytics = _load_analytics()
    analytics.setdefault("book", {})["multi_pull_enabled"] = True
    level_bl = [5_000.0] * 270 + [80_000.0] * 30
    mod = BookIntegrityModule(
        session_date=date(2026, 11, 23),
        config_hash="testcfg",
        run_id="REPLAY-vhm-multi",
        analytics=analytics,
        level_size_baseline=level_bl,
        prior_level_size_sessions=5,
        market_rules={
            "tick_size": {
                "HOSE": [
                    {"below": 10000, "tick": 10},
                    {"below": 50000, "tick": 50},
                    {"below": None, "tick": 100},
                ]
            },
            "continuous_phases": ["CONT_AM", "CONT_PM"],
        },
    )
    for row in rows:
        ts = datetime.fromisoformat(str(row["ts"]))
        mod.on_snapshot(
            "VHM",
            _row_to_snap(row),
            ts=ts,
            phase="CONT_AM",
            cum_vol=int(row["cum_vol"]) if row.get("cum_vol") is not None else None,
            cum_val=float(row["cum_val"]) if row.get("cum_val") is not None else None,
            last=float(row["last_px"]) if row.get("last_px") is not None else None,
            floor=float(row["floor_px"]) if row.get("floor_px") is not None else 0.0,
            ceiling=float(row["ceiling_px"]) if row.get("ceiling_px") is not None else 1e9,
            exchange="HOSE",
        )
    mod.flush_lookahead()

    multis = [e for e in mod.events if e["kind"] == "MULTI_LEVEL_PULL"]
    assert multis, f"expected MULTI_LEVEL_PULL, kinds={[e['kind'] for e in mod.events]}"
    # Prefer the cluster near 11:17
    # Prefer the richest multi (full 11:17 cluster)
    multis_sorted = sorted(multis, key=lambda e: -int(e["details"]["total_qty"]))
    m = multis_sorted[0]
    det = m["details"]
    levels = {float(x["price"]): int(x["gross_drop"]) for x in det["levels"]}
    assert 60500.0 in levels
    assert 60600.0 in levels
    assert 60700.0 in levels
    assert int(det["total_qty"]) >= 390_000
    # L1 60500 alone should not PULL at ~69% in the first second of 11:17
    pulls_l1_early = [
        e
        for e in mod.events
        if e["kind"] == "PULL"
        and float(e["price"]) == 60500.0
        and e["ts"].hour == 4
        and e["ts"].minute == 17
        and e["ts"].second <= 5
    ]
    assert pulls_l1_early == [], f"unexpected early L1 PULL: {pulls_l1_early}"
    # Later same-session PULLs at 60,600 / 60,800 must remain
    assert any(
        e["kind"] == "PULL"
        and float(e["price"]) == 60600.0
        and int(e["details"]["net_cancel"]) >= 200_000
        for e in mod.events
    )
    assert any(
        e["kind"] == "PULL"
        and float(e["price"]) == 60800.0
        and int(e["details"]["net_cancel"]) >= 180_000
        for e in mod.events
    )
