"""FORMULAS §B8.4 — FPT BID seq 122433..122885 must not emit MULTI_LEVEL_PULL."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import yaml

from undercurrent.analytics.book import BookLevel, BookSnapshot
from undercurrent.engine.book_integrity_module import BookIntegrityModule

FIXTURE = Path("tests/fixtures/neo/fpt_level_shift_122433_2026-11-23.json")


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


def test_fpt_level_shift_no_multi_pull() -> None:
    assert FIXTURE.is_file()
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    analytics = _load_analytics()
    analytics.setdefault("book", {})["multi_pull_enabled"] = True
    # Cold-start wall threshold low enough that Σ GrossDrop would otherwise fire
    level_bl = [1_000.0] * 270 + [20_000.0] * 30
    mod = BookIntegrityModule(
        session_date=date(2026, 11, 23),
        config_hash="testcfg",
        run_id="REPLAY-fpt-level-shift",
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
            "FPT",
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

    # v5 false positive: MULTI @09:17:23.075 (42k = mid-shift 45050 + 45100).
    # Level-shift @22.470 + short-lived 45050 qty must not count; single-level
    # 21k at 45100 is not MULTI (≥2 levels).
    multis = [e for e in mod.events if e["kind"] == "MULTI_LEVEL_PULL"]
    assert multis == [], f"spurious MULTI_LEVEL_PULL: {multis}"
