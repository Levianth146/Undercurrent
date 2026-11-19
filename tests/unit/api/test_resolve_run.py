"""resolve_run quality + DUPLICATE_RUNS."""

from __future__ import annotations

from datetime import date
from typing import Any
from unittest.mock import MagicMock

import pytest

from undercurrent.api.deps import DuplicateRunsError, resolve_run


def _conn_with(
    *,
    stage: dict[str, Any] | None,
    run_ids: list[str],
    has_bars: bool = True,
) -> MagicMock:
    conn = MagicMock()

    def execute(stmt: Any, params: Any = None) -> Any:
        sql = str(stmt)
        result = MagicMock()
        if "ops.stage_run" in sql or "FROM ops.stage_run" in sql:
            # get_stage_run uses mappings().first()
            pass
        if "DISTINCT run_id" in sql or "analytics.alert" in sql:
            result.fetchall.return_value = [(r,) for r in run_ids]
            return result
        if "analytics.bar" in sql and "LIMIT 1" in sql:
            result.first.return_value = (1,) if has_bars else None
            return result
        result.fetchall.return_value = []
        result.first.return_value = None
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
    conn = _conn_with(stage=stage, run_ids=[])
    r = resolve_run(conn, session_date=d, engine_config_hash="hash1")
    assert r.run_id == "REPLAY-2026-11-16-abc"
    assert r.quality == "OK"
    assert r.stage_hint is None


def test_stale_same_run(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import deps as deps_mod

    d = date(2026, 11, 16)
    stage = {
        "status": "error",
        "output_hashes": {"run_id": "REPLAY-1", "config_hash": "hash1"},
    }
    monkeypatch.setattr(deps_mod, "get_stage_run", lambda *a, **k: stage)
    conn = _conn_with(stage=stage, run_ids=[])
    r = resolve_run(conn, session_date=d, engine_config_hash="hash1")
    assert r.run_id == "REPLAY-1"
    assert r.quality == "STALE"
    assert r.stage_hint is not None


def test_duplicate_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import deps as deps_mod

    d = date(2026, 11, 16)
    monkeypatch.setattr(deps_mod, "get_stage_run", lambda *a, **k: None)
    conn = _conn_with(stage=None, run_ids=["r1", "r2"])
    with pytest.raises(DuplicateRunsError) as ei:
        resolve_run(conn, session_date=d, engine_config_hash="hash1")
    assert ei.value.run_ids == ["r1", "r2"]


def test_no_data(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import deps as deps_mod

    d = date(2026, 11, 16)
    monkeypatch.setattr(deps_mod, "get_stage_run", lambda *a, **k: None)
    conn = _conn_with(stage=None, run_ids=[], has_bars=False)
    r = resolve_run(conn, session_date=d, engine_config_hash="hash1")
    assert r.quality == "NO_DATA"
    assert r.run_id is None
