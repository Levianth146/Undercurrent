"""Deterministic run_id / config_hash."""

from __future__ import annotations

from pathlib import Path

from undercurrent.engine.run_id import bars_hash, config_hash, make_run_id


def test_run_id_no_wall_clock(tmp_path: Path) -> None:
    a = tmp_path / "a.yaml"
    b = tmp_path / "b.yaml"
    a.write_text("x: 1\n", encoding="utf-8")
    b.write_text("y: 2\n", encoding="utf-8")
    h = config_hash(a, b)
    r1 = make_run_id(mode="REPLAY", session_date="2026-11-16", git="abc123def456", cfg_hash=h)
    r2 = make_run_id(mode="REPLAY", session_date="2026-11-16", git="abc123def456", cfg_hash=h)
    assert r1 == r2
    assert "REPLAY-2026-11-16-" in r1


def test_bars_hash_stable() -> None:
    rows = [
        {"symbol": "FPT", "bar_sec": 15, "vol": 1},
        {"symbol": "AAA", "bar_sec": 15, "vol": 2},
    ]
    h1 = bars_hash(rows)
    h2 = bars_hash(rows)
    assert h1 == h2
    assert h1.startswith("sha256:")
