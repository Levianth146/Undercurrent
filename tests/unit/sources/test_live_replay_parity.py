"""LiveSource vs ReplaySource ordered stream parity (temp bronze)."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import pytest

from undercurrent.sources.live import LiveSource
from undercurrent.sources.replay import ReplaySource


@pytest.mark.asyncio
async def test_live_tail_matches_replay_on_copied_fixture(tmp_path: Path) -> None:
    src = Path("tests/fixtures/neo/bronze_slice_2026-11-16/NEO")
    if not src.is_dir():  # noqa: ASYNC240 — fixture probe before async body
        pytest.skip("fixture missing")
    dest = tmp_path / "2026-11-16" / "NEO"
    dest.mkdir(parents=True)
    files = sorted(src.glob("*.jsonl.zst"))  # noqa: ASYNC240 — local fixture listing
    assert files
    for f in files:
        shutil.copy2(f, dest / f.name)

    replay = ReplaySource(bronze_root=tmp_path, session_date="2026-11-16", provider="NEO")
    replay_keys = [(r.recv_ts, r.seq) async for r in replay.events()]
    if not replay_keys:
        pytest.skip("no replay records")

    live = LiveSource(
        bronze_root=tmp_path, session_date="2026-11-16", provider="NEO", poll_sec=0.05
    )

    async def collect_n(n: int) -> list[tuple[object, int]]:
        out: list[tuple[object, int]] = []
        agen = live.events()
        try:
            while len(out) < n:
                rec = await asyncio.wait_for(agen.__anext__(), timeout=5.0)
                out.append((rec.recv_ts, rec.seq))
        finally:
            await agen.aclose()
        return out

    live_keys = await collect_n(len(replay_keys))
    assert live_keys == replay_keys
