from __future__ import annotations

from pathlib import Path

from undercurrent.store.ingest import run_ingest

SLICE = Path("tests/fixtures/neo/bronze_slice_2026-11-16")


def test_dry_run_slice_does_not_need_db() -> None:
    code, state, issues, _t = run_ingest(
        session_date="2026-11-16",
        bronze_root=SLICE,
        dry_run=True,
    )
    assert code == 0
    assert state.frames_seen > 0
    # _conn skipped → no crash
    assert isinstance(issues, list)
