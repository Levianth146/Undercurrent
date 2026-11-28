"""verify_locks: hashing stored rows must equal the hashes the engine saved (2026-11-23).

Reads the dev analytics DB (read-only). The saved path uses ``stage_run.output_hashes``;
the fallback path rehashes the stored rows.
"""

from __future__ import annotations

import importlib.util
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from undercurrent.engine.run_id import config_hash
from undercurrent.store.db import make_engine

_ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "verify_locks_fb", _ROOT / "scripts" / "verify_locks.py"
)
assert _SPEC and _SPEC.loader
vl = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(vl)

DAY = date(2026, 11, 23)


def test_fallback_and_saved_hash_paths_agree(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = config_hash(Path("configs/analytics.yaml"), Path("configs/market_rules.yaml"))
    try:
        conn_cm = make_engine().connect()
        conn = conn_cm.__enter__()
    except OperationalError:
        pytest.skip("dev database not reachable")
    try:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        row = vl.get_stage_run(conn, session_date=DAY, stage="engine")
        if not row or row.get("status") != "ok":
            pytest.skip(f"no completed engine run for {DAY}")
        saved = vl._hashes_for_day(conn, DAY, cfg)
        monkeypatch.setattr(vl, "get_stage_run", lambda *_a, **_k: None)
        fallback = vl._hashes_for_day(conn, DAY, cfg)
    finally:
        conn_cm.__exit__(None, None, None)
    for key in ("metrics_alerts_hash", "book_events_alerts_hash", "bars_hash"):
        assert fallback[key] == saved[key], key
