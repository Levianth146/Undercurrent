"""CLI submit marks engine dirty in the same begin() as insert (source check)."""

from __future__ import annotations

from pathlib import Path


def test_cli_mark_dirty_inside_submit_block() -> None:
    src = Path("src/undercurrent/execution/cli.py").read_text(encoding="utf-8")
    # Nested begin for dirty must not exist after submit path
    assert "mark_engine_dirty_from(conn, from_date=d0)" in src
    assert "with engine.begin() as dconn:" not in src
