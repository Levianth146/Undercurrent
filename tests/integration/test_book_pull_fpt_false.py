"""Regression: real FPT ASK 50,900 window must not emit a false PULL (§B8 net + §B8a)."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import yaml

from undercurrent.analytics.book import BookLevel, BookSnapshot
from undercurrent.engine.book_integrity_module import BookIntegrityModule

FIXTURE = Path("tests/fixtures/neo/fpt_pull_false_2026-11-16.json")


def _load_analytics() -> dict:
    path = Path("configs/analytics.yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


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


def test_fpt_false_pull_window_emits_zero_pulls() -> None:
    assert FIXTURE.is_file(), f"missing fixture {FIXTURE}"
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(rows) >= 50

    analytics = _load_analytics()
    # Prior baseline so walls can arm immediately (pct90 regime after warm-up)
    level_bl = [100.0] * 290 + [20_000.0] * 10
    mod = BookIntegrityModule(
        session_date=date(2026, 11, 16),
        config_hash="testcfg",
        run_id="REPLAY-fpt-false",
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
            "FPT",
            _row_to_snap(row),
            ts=ts,
            phase="CONT_AM",
            cum_vol=int(row["cum_vol"]) if row.get("cum_vol") is not None else None,
            cum_val=float(row["cum_val"]) if row.get("cum_val") is not None else None,
            last=float(row["last_px"]) if row.get("last_px") is not None else None,
            floor=float(row["floor_px"]) if row.get("floor_px") is not None else 0.0,
            ceiling=float(row["ceil_px"]) if row.get("ceil_px") is not None else 1e12,
            exchange="HOSE",
            bronze_ref=bronze,
        )
    mod.flush_lookahead()

    # Target regression: ASK 50,900 false PULL (§B8a flicker). L1 at_touch
    # PULLs elsewhere in the window are in-scope under §B8.3.
    ask_50900 = [
        e
        for e in mod.events
        if e.get("kind") == "PULL"
        and str(e.get("side") or "").upper() == "ASK"
        and float(e.get("price") or 0) == 50900.0
    ]
    assert ask_50900 == [], f"expected 0 ASK 50900 pulls, got {ask_50900}"
