"""Regression: VIC ASK 240700 PULL must emit once (no re-fire while residual stays).

Fixture: accepted quotes 2026-11-20 14:26–14:28:20 VIC (bronze-derived via silver).
Expect exactly one PULL at 240700 with net_cancel == 18600.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import yaml

from undercurrent.analytics.book import BookLevel, BookSnapshot
from undercurrent.engine.book_integrity_module import BookIntegrityModule

FIXTURE = Path("tests/fixtures/neo/vic_pull_latch_2026-11-20.json")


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


def test_vic_240700_pull_emits_once_net_cancel_18600() -> None:
    assert FIXTURE.is_file(), f"missing fixture {FIXTURE}"
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(rows) >= 50

    analytics = _load_analytics()
    # Warm baseline so 22.9k wall arms (p95 of prior level sizes)
    level_bl = [100.0] * 290 + [5_000.0] * 10
    mod = BookIntegrityModule(
        session_date=date(2026, 11, 20),
        config_hash="testcfg-latch",
        run_id="REPLAY-vic-latch",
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
        ref = row.get("bronze_ref")
        bronze = None
        if isinstance(ref, str) and ":" in ref:
            f, _, s = ref.rpartition(":")
            try:
                bronze = {"file": f, "seq": int(s)}
            except ValueError:
                bronze = {"file": f, "seq": s}
        mod.on_snapshot(
            "VIC",
            _row_to_snap(row),
            ts=ts,
            phase=str(row.get("phase") or "CONT_PM"),
            cum_vol=int(row["cum_vol"]) if row.get("cum_vol") is not None else None,
            cum_val=float(row["cum_val"]) if row.get("cum_val") is not None else None,
            last=float(row["last_px"]) if row.get("last_px") is not None else None,
            floor=float(row.get("floor_px") or 0),
            ceiling=float(row.get("ceil_px") or 1e9),
            exchange="HOSE",
            bronze_ref=bronze,
        )
    mod.flush_lookahead()

    pulls = [
        e
        for e in mod.events
        if e.get("kind") == "PULL" and float(e.get("price") or 0) == 240700.0
    ]
    assert len(pulls) == 1, f"expected 1 PULL at 240700, got {len(pulls)}"
    det = pulls[0].get("details") or {}
    assert int(det.get("net_cancel") or 0) == 18600
    assert int(pulls[0].get("qty") or 0) == 22900
