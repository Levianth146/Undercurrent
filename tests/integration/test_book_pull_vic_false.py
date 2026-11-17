"""Regression: VIC BID event-2081 window — virtual book ⇒ 0 pull, BID SWEEP, 0 cancel at walls."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

from undercurrent.analytics.book import (
    BookLevel,
    BookSide,
    BookSnapshot,
    VirtualBookState,
    cancellations_per_level,
    removed_depth_per_level,
)
from undercurrent.engine.book_integrity_module import BookIntegrityModule

FIXTURE = Path("tests/fixtures/neo/vic_pull_false_2081_2026-11-16.json")
WALL_PRICES = {248900.0, 248800.0, 248700.0}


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


def test_vic_2081_window_no_false_pull_has_bid_sweep() -> None:
    assert FIXTURE.is_file(), f"missing fixture {FIXTURE}"
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(rows) >= 10

    analytics = _load_analytics()
    level_bl = [100.0] * 290 + [5_000.0] * 10
    mod = BookIntegrityModule(
        session_date=date(2026, 11, 16),
        config_hash="testcfg",
        run_id="REPLAY-vic-2081",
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

    pulls = [e for e in mod.events if e.get("kind") == "PULL"]
    assert pulls == [], f"expected 0 pulls, got {pulls}"

    st = mod._states["VIC"]
    open_bid = [s for s in st.open_sweeps if s.side is BookSide.BID]
    assert open_bid, "expected an open BID sweep after the 248900 level was consumed"

    # Close via CENSORED_CAP so a SWEEP event is persisted (fixture window is short)
    last = rows[-1]
    last_ts = datetime.fromisoformat(str(last["ts"]))
    mod.on_snapshot(
        "VIC",
        _row_to_snap(last),
        ts=last_ts + timedelta(seconds=121),
        phase="CONT_AM",
        cum_vol=int(last["cum_vol"]) if last.get("cum_vol") is not None else None,
        cum_val=float(last["cum_val"]) if last.get("cum_val") is not None else None,
        last=float(last["last_px"]) if last.get("last_px") is not None else None,
        floor=float(last["floor_px"]) if last.get("floor_px") is not None else 0.0,
        ceiling=float(last["ceil_px"]) if last.get("ceil_px") is not None else 1e12,
        exchange="HOSE",
    )
    mod.flush_lookahead()

    sweeps_bid = [
        e for e in mod.events if e.get("kind") == "SWEEP" and e.get("side") == "BID"
    ]
    assert sweeps_bid, "expected at least one BID SWEEP event"

    # Replay attribution: cancels at the three consumed bid levels must be 0
    vb = VirtualBookState()
    prev_snap: BookSnapshot | None = None
    prev_cum: int | None = None
    prev_last: float | None = None
    for row in rows:
        snap = _row_to_snap(row)
        cum = int(row["cum_vol"]) if row.get("cum_vol") is not None else None
        last = float(row["last_px"]) if row.get("last_px") is not None else None
        if vb.observed is None:
            vb.reset(snap)
        elif prev_snap is not None and prev_cum is not None:
            dvol = max(0, (cum or prev_cum) - prev_cum)
            attr = vb.on_interval(
                cur=snap,
                delta_vol=dvol,
                last_px=last if last is not None else (prev_last or 0.0),
                prev_last=prev_last if prev_last is not None else (last or 0.0),
            )
            rem = removed_depth_per_level(prev_snap, snap, side=BookSide.BID)
            exec_m = (
                attr.exec_bid_since_observed if attr.book_changed else attr.exec_bid
            )
            cancel = cancellations_per_level(rem, exec_m, ambiguous=attr.ambiguous)
            for px in WALL_PRICES:
                assert cancel.get(px, 0) == 0, (row["ts"], px, cancel, rem, exec_m)
        prev_snap, prev_cum, prev_last = snap, cum, last
