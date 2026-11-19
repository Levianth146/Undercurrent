"""resolve_run quality + DUPLICATE_RUNS + DEGRADED dq_flags."""

from __future__ import annotations

from datetime import date
from typing import Any
from unittest.mock import MagicMock

import pytest

from undercurrent.api.deps import DuplicateRunsError, resolve_run


def _conn_with(
    *,
    run_ids: list[str],
    has_bars: bool = True,
    warn_types: list[str] | None = None,
    disc_n: int = 0,
    gap_n: int = 0,
    partial_n: int = 0,
    no_data_n: int = 0,
    mal_n: int = 0,
) -> MagicMock:
    conn = MagicMock()
    warn_types = list(warn_types or [])

    def execute(stmt: Any, params: Any = None) -> Any:
        sql = str(stmt)
        result = MagicMock()
        if "DISTINCT run_id" in sql or "analytics.alert" in sql:
            result.fetchall.return_value = [(r,) for r in run_ids]
            return result
        if "analytics.bar" in sql and "LIMIT 1" in sql:
            result.first.return_value = (1,) if has_bars else None
            return result
        if "DISTINCT issue_type" in sql:
            result.scalars.return_value.all.return_value = list(warn_types)
            return result
        if "FEED_GAP" in sql:
            result.scalar.return_value = gap_n
            return result
        if "WS_DISCONNECT" in sql:
            result.scalar.return_value = disc_n
            return result
        if "MALFORMED" in sql:
            result.scalar.return_value = mal_n
            return result
        if "NO_DATA" in sql and "analytics.bar" in sql:
            result.scalar.return_value = no_data_n
            return result
        if "PARTIAL" in sql and "analytics.bar" in sql:
            result.scalar.return_value = partial_n
            return result
        if "ops.dq_issue" in sql:
            result.scalar.return_value = 0
            result.scalars.return_value.all.return_value = []
            return result
        result.fetchall.return_value = []
        result.first.return_value = None
        result.scalar.return_value = 0
        result.scalars.return_value.all.return_value = []
        result.mappings.return_value.first.return_value = None
        return result

    conn.execute.side_effect = execute
    return conn


def test_ok_from_stage_output_hashes(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import deps as deps_mod

    d = date(2026, 11, 16)
    stage = {
        "status": "ok",
        "output_hashes": {"run_id": "REPLAY-2026-11-16-abc", "config_hash": "hash1"},
    }
    monkeypatch.setattr(deps_mod, "get_stage_run", lambda *a, **k: stage)
    monkeypatch.setattr(deps_mod, "active_engine_config_hash", lambda: "hash1")
    conn = _conn_with(run_ids=[])
    r = resolve_run(conn, session_date=d, engine_config_hash="hash1")
    assert r.run_id == "REPLAY-2026-11-16-abc"
    assert r.quality == "OK"
    assert r.stage_hint is None
    assert r.dq_flags == []


def test_stale_same_run(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import deps as deps_mod

    d = date(2026, 11, 16)
    stage = {
        "status": "error",
        "output_hashes": {"run_id": "REPLAY-1", "config_hash": "hash1"},
    }
    monkeypatch.setattr(deps_mod, "get_stage_run", lambda *a, **k: stage)
    conn = _conn_with(run_ids=[])
    r = resolve_run(conn, session_date=d, engine_config_hash="hash1")
    assert r.run_id == "REPLAY-1"
    assert r.quality == "STALE"
    assert r.stage_hint is not None


def test_stale_with_dq_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import deps as deps_mod

    d = date(2026, 11, 16)
    stage = {
        "status": "dirty",
        "output_hashes": {"run_id": "REPLAY-1", "config_hash": "hash1"},
    }
    monkeypatch.setattr(deps_mod, "get_stage_run", lambda *a, **k: stage)
    conn = _conn_with(run_ids=[], warn_types=["STALE_REGRESS"], gap_n=3)
    r = resolve_run(conn, session_date=d, engine_config_hash="hash1")
    assert r.quality == "STALE"
    assert "STALE_REGRESS" in r.dq_flags
    assert "feed_gap_bars" in r.dq_flags
    assert "dq_issue_warn_or_error" not in r.dq_flags


def test_degraded_from_dq(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import deps as deps_mod

    d = date(2026, 11, 16)
    stage = {
        "status": "ok",
        "output_hashes": {"run_id": "REPLAY-1", "config_hash": "hash1"},
    }
    monkeypatch.setattr(deps_mod, "get_stage_run", lambda *a, **k: stage)
    conn = _conn_with(run_ids=[], disc_n=1, warn_types=["WS_DISCONNECT"])
    r = resolve_run(conn, session_date=d, engine_config_hash="hash1")
    assert r.quality == "DEGRADED"
    assert "WS_DISCONNECT" in r.dq_flags
    assert "dq_issue_warn_or_error" not in r.dq_flags


def test_duplicate_runs_table_path(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import deps as deps_mod

    d = date(2026, 11, 16)
    monkeypatch.setattr(deps_mod, "get_stage_run", lambda *a, **k: None)
    conn = _conn_with(run_ids=["r1", "r2"])
    with pytest.raises(DuplicateRunsError) as ei:
        resolve_run(conn, session_date=d, engine_config_hash="hash1")
    assert ei.value.run_ids == ["r1", "r2"]


def test_duplicate_runs_on_stage_run_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """DISTINCT alert∪book_event >1 even when stage_run has a run_id → DUPLICATE_RUNS."""
    from undercurrent.api import deps as deps_mod

    d = date(2026, 11, 16)
    stage = {
        "status": "ok",
        "output_hashes": {"run_id": "r1", "config_hash": "hash1"},
    }
    monkeypatch.setattr(deps_mod, "get_stage_run", lambda *a, **k: stage)
    conn = _conn_with(run_ids=["r1", "r2"])
    with pytest.raises(DuplicateRunsError) as ei:
        resolve_run(conn, session_date=d, engine_config_hash="hash1")
    assert set(ei.value.run_ids) == {"r1", "r2"}


def test_no_data(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import deps as deps_mod

    d = date(2026, 11, 16)
    monkeypatch.setattr(deps_mod, "get_stage_run", lambda *a, **k: None)
    conn = _conn_with(run_ids=[], has_bars=False)
    r = resolve_run(conn, session_date=d, engine_config_hash="hash1")
    assert r.quality == "NO_DATA"
    assert r.run_id is None
