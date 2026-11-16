"""F005 pull wiring: cancels → detect vs walls@t−1 → on_snapshot(t); cancel_at_wall lifecycle."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import yaml

from undercurrent.analytics.book import BookLevel, BookSide, BookSnapshot
from undercurrent.engine.book_integrity_module import BookIntegrityModule


def _load_analytics() -> dict:
    path = Path("configs/analytics.yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _snap(
    bids: list[tuple[float, int]],
    asks: list[tuple[float, int]],
) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(p, q) for p, q in bids],
        ask=[BookLevel(p, q) for p, q in asks],
    )


def _mod() -> BookIntegrityModule:
    analytics = _load_analytics()
    analytics = dict(analytics)
    book = dict(analytics.get("book") or {})
    book["level_size_min_points"] = 10
    analytics["book"] = book
    return BookIntegrityModule(
        session_date=date(2026, 11, 16),
        config_hash="testcfg",
        run_id="REPLAY-pull",
        analytics=analytics,
        level_size_baseline=[50.0] * 9 + [1000.0],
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


def _feed(
    mod: BookIntegrityModule,
    snap: BookSnapshot,
    *,
    ts: datetime,
    cum: int,
    last: float,
    seq: int,
) -> None:
    mod.on_snapshot(
        "HPG",
        snap,
        ts=ts,
        phase="CONT_AM",
        cum_vol=cum,
        cum_val=float(cum) * last,
        last=last,
        floor=10000.0,
        ceiling=30000.0,
        exchange="HOSE",
        bronze_ref={"file": "neo_test.jsonl.zst", "seq": seq},
    )


def test_pull_fires_when_armed_wall_cancelled_with_approach() -> None:
    """Wall armed (2 snaps), price approaches, wall cancelled → exactly one PULL."""
    mod = _mod()
    t0 = datetime(2026, 11, 16, 2, 30, 0, tzinfo=UTC)
    # dist(21200, 21100)=2 @ tick 50; wall qty 1000 ≥ pct90
    wall_present = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21100.0, 50), (21150.0, 50), (21200.0, 1000)],
    )
    approached = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21200.0, 1000), (21250.0, 40)],
    )
    # Wall cancelled; cum_vol flat → cancel ≈ removed
    cancelled = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21250.0, 40), (21300.0, 30)],
    )

    _feed(mod, wall_present, ts=t0, cum=1000, last=21100.0, seq=1)
    _feed(mod, wall_present, ts=t0 + timedelta(seconds=1), cum=1000, last=21100.0, seq=2)

    st = mod._states["HPG"]
    assert st.walls is not None
    wall = st.walls.armed_wall(BookSide.ASK, 21200.0)
    assert wall is not None
    assert wall.t0 == t0 + timedelta(seconds=1)
    assert wall.qty0 == 1000
    assert wall.dist_t0 == 2
    assert st.cancel_at_wall[(BookSide.ASK, 21200.0)] == 0

    _feed(mod, approached, ts=t0 + timedelta(seconds=2), cum=1000, last=21150.0, seq=3)
    _feed(mod, cancelled, ts=t0 + timedelta(seconds=3), cum=1000, last=21150.0, seq=4)

    pulls = [e for e in mod.events if e.get("kind") == "PULL"]
    assert len(pulls) == 1
    ev = pulls[0]
    assert ev["side"] == "ASK"
    assert ev["price"] == 21200.0
    assert ev["qty"] == 1000
    d = ev["details"]
    assert d["t0"] == (t0 + timedelta(seconds=1)).isoformat()
    assert d["t1"] == (t0 + timedelta(seconds=3)).isoformat()
    assert d["distance_ticks_before"] == 2
    assert d["distance_ticks_after"] == 1
    assert any(r.get("file") == "neo_test.jsonl.zst" for r in d["bronze_refs"])
    assert any(r.get("seq") in (3, 4) for r in d["bronze_refs"])


def test_wall_consumed_by_trades_is_not_a_pull() -> None:
    """Wall removed by §B5 exec (Δvol), not cancel → must NOT emit PULL."""
    mod = _mod()
    t0 = datetime(2026, 11, 16, 2, 30, 0, tzinfo=UTC)
    wall_present = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21100.0, 50), (21150.0, 50), (21200.0, 1000)],
    )
    approached = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21200.0, 1000), (21250.0, 40)],
    )
    # Wall gone from book; trades walk L1 then wall (last ≥ 21200, Δvol covers wall)
    consumed = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21250.0, 40), (21300.0, 30)],
    )

    _feed(mod, wall_present, ts=t0, cum=1000, last=21100.0, seq=1)
    _feed(mod, wall_present, ts=t0 + timedelta(seconds=1), cum=1000, last=21100.0, seq=2)
    _feed(mod, approached, ts=t0 + timedelta(seconds=2), cum=1000, last=21150.0, seq=3)

    assert mod._states["HPG"].walls is not None
    assert mod._states["HPG"].walls.armed_wall(BookSide.ASK, 21200.0) is not None

    # +1050 vol: 50@21150 + 1000@21200 → cancel at wall ≈ 0
    _feed(
        mod,
        consumed,
        ts=t0 + timedelta(seconds=3),
        cum=2050,
        last=21200.0,
        seq=4,
    )

    pulls = [e for e in mod.events if e.get("kind") == "PULL"]
    assert pulls == []
