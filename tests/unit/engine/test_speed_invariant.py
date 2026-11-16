"""SPEED pacing must not change bars_hash (mock sleep)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

from undercurrent.engine.main import run_engine


def _args(speed: int) -> object:
    class A:
        date = "2026-11-16"
        mode = "REPLAY"
        speed = 0
        bronze_root = str(Path("tests/fixtures/neo/bronze_slice_2026-11-16"))
        bars = True
        config = None
        dry_run = True

    a = A()
    a.speed = speed
    return a


def test_speed_0_and_10_same_hash(capsys: object) -> None:
    with patch("undercurrent.engine.main.asyncio.sleep", new_callable=AsyncMock):
        run_engine(_args(0))  # type: ignore[arg-type]
        out0 = capsys.readouterr().out  # type: ignore[attr-defined]
        run_engine(_args(10))  # type: ignore[arg-type]
        out10 = capsys.readouterr().out  # type: ignore[attr-defined]
    h0 = [x for x in out0.split() if x.startswith("bars_hash=")][0]
    h10 = [x for x in out10.split() if x.startswith("bars_hash=")][0]
    assert h0 == h10
