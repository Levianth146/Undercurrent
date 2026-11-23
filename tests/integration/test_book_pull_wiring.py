"""F005 pull wiring: NetCancel + next-snap confirm; trade-consumed non-pull."""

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
    """Wall armed (2 distinct states + age), cancel, confirm window → one PULL."""
    mod = _mod()
    t0 = datetime(2026, 11, 16, 2, 30, 0, tzinfo=UTC)
    wall_a = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21100.0, 50), (21150.0, 50), (21200.0, 1000)],
    )
    wall_b = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21100.0, 50), (21150.0, 50), (21200.0, 1001)],
    )
    approached = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21200.0, 1001), (21250.0, 40)],
    )
    cancelled = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21250.0, 40), (21300.0, 30)],
    )
    # Confirm: wall still absent (after confirm_window)
    confirmed = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21250.0, 40), (21300.0, 30)],
    )

    _feed(mod, wall_a, ts=t0, cum=1000, last=21100.0, seq=1)
    _feed(mod, wall_b, ts=t0 + timedelta(seconds=1), cum=1000, last=21100.0, seq=2)
    # look-ahead: third feed processes second (arm)
    _feed(mod, wall_b, ts=t0 + timedelta(seconds=2), cum=1000, last=21100.0, seq=3)

    st = mod._states["HPG"]
    assert st.walls is not None
    wall = st.walls.armed_wall(BookSide.ASK, 21200.0)
    assert wall is not None
    assert wall.qty0 == 1001
    assert wall.dist_t0 == 2

    _feed(mod, approached, ts=t0 + timedelta(seconds=3), cum=1000, last=21150.0, seq=4)
    _feed(mod, cancelled, ts=t0 + timedelta(seconds=4), cum=1000, last=21150.0, seq=5)
    # confirm_window = max(stale_book_max_sec, 1.0) → need ≥1s after cancel
    _feed(mod, confirmed, ts=t0 + timedelta(seconds=5.1), cum=1000, last=21150.0, seq=6)
    mod.flush_lookahead()

    pulls = [e for e in mod.events if e.get("kind") == "PULL"]
    assert len(pulls) == 1
    ev = pulls[0]
    assert ev["side"] == "ASK"
    assert ev["price"] == 21200.0
    assert ev["qty"] == 1001
    d = ev["details"]
    assert d["distance_ticks_before"] == 2
    assert d["distance_ticks_after"] == 1
    assert d["net_cancel"] >= 800
    assert any(r.get("file") == "neo_test.jsonl.zst" for r in d["bronze_refs"])

    # Residual level stays thin for many frames — must NOT re-emit same wall.t0
    for i in range(12):
        _feed(
            mod,
            confirmed,
            ts=t0 + timedelta(seconds=6 + i),
            cum=1000,
            last=21150.0,
            seq=7 + i,
        )
    mod.flush_lookahead()
    pulls2 = [e for e in mod.events if e.get("kind") == "PULL"]
    assert len(pulls2) == 1, f"PULL latch failed: {len(pulls2)} events"


def test_wall_consumed_by_trades_is_not_a_pull() -> None:
    """Wall removed by §B5 exec (Δvol), not net cancel → must NOT emit PULL."""
    mod = _mod()
    t0 = datetime(2026, 11, 16, 2, 30, 0, tzinfo=UTC)
    wall_a = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21100.0, 50), (21150.0, 50), (21200.0, 1000)],
    )
    wall_b = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21100.0, 50), (21150.0, 50), (21200.0, 1001)],
    )
    approached = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21200.0, 1001), (21250.0, 40)],
    )
    consumed = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21250.0, 40), (21300.0, 30)],
    )

    _feed(mod, wall_a, ts=t0, cum=1000, last=21100.0, seq=1)
    _feed(mod, wall_b, ts=t0 + timedelta(seconds=1), cum=1000, last=21100.0, seq=2)
    _feed(mod, wall_b, ts=t0 + timedelta(seconds=2), cum=1000, last=21100.0, seq=3)
    _feed(mod, approached, ts=t0 + timedelta(seconds=3), cum=1000, last=21150.0, seq=4)
    _feed(
        mod,
        consumed,
        ts=t0 + timedelta(seconds=4),
        cum=2051,
        last=21200.0,
        seq=5,
    )
    _feed(
        mod,
        consumed,
        ts=t0 + timedelta(seconds=5.1),
        cum=2051,
        last=21200.0,
        seq=6,
    )
    mod.flush_lookahead()

    pulls = [e for e in mod.events if e.get("kind") == "PULL"]
    assert pulls == []


def test_a_b_a_restore_suppresses_pull() -> None:
    """Bug 2 — level restored above q_t1 within confirm window → no PULL."""
    mod = _mod()
    t0 = datetime(2026, 11, 16, 2, 30, 0, tzinfo=UTC)
    wall_a = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21100.0, 50), (21150.0, 50), (21200.0, 1000)],
    )
    wall_b = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21100.0, 50), (21150.0, 50), (21200.0, 1001)],
    )
    approached = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21200.0, 1001), (21250.0, 40)],
    )
    dipped = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21200.0, 100), (21250.0, 40)],
    )
    restored = _snap(
        [(21050.0, 100), (21000.0, 80), (20950.0, 60)],
        [(21150.0, 50), (21200.0, 1001), (21250.0, 40)],
    )

    _feed(mod, wall_a, ts=t0, cum=1000, last=21100.0, seq=1)
    _feed(mod, wall_b, ts=t0 + timedelta(seconds=1), cum=1000, last=21100.0, seq=2)
    _feed(mod, wall_b, ts=t0 + timedelta(seconds=2), cum=1000, last=21100.0, seq=3)
    _feed(mod, approached, ts=t0 + timedelta(seconds=3), cum=1000, last=21150.0, seq=4)
    _feed(mod, dipped, ts=t0 + timedelta(seconds=4), cum=1000, last=21150.0, seq=5)
    # restore before confirm deadline (STALE_BOOK A→B→A)
    _feed(mod, restored, ts=t0 + timedelta(seconds=4.5), cum=1000, last=21150.0, seq=6)
    _feed(mod, restored, ts=t0 + timedelta(seconds=5.5), cum=1000, last=21150.0, seq=7)
    mod.flush_lookahead()

    pulls = [e for e in mod.events if e.get("kind") == "PULL"]
    assert pulls == []
    assert mod._states["HPG"].stale_book_n >= 1
