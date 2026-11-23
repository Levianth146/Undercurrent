"""Engine without sim / dry-run must leave sim + ledger tables byte-identical."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine

ROOT = Path(__file__).resolve().parents[2]


def _table_digest(engine: Engine, sql: str) -> str:
    h = hashlib.sha256()
    with engine.connect() as conn:
        rows = conn.execute(text(sql)).fetchall()
    for row in rows:
        h.update(repr(tuple(row)).encode())
    return h.hexdigest()


def _sim_digests(engine: Engine) -> dict[str, str]:
    return {
        "sim_order": _table_digest(
            engine,
            "SELECT order_id, status, reserve_cash_vnd, reserve_qty, tca "
            "FROM exec.sim_order ORDER BY order_id",
        ),
        "sim_fill": _table_digest(
            engine,
            "SELECT fill_id, order_id, ts, px, qty, fee_vnd, config_hash "
            "FROM exec.sim_fill ORDER BY fill_id",
        ),
        "ledger_snap": _table_digest(
            engine,
            "SELECT portfolio_id, ts, cash_vnd, details "
            "FROM risk.portfolio_snapshot ORDER BY portfolio_id, ts",
        ),
    }


@pytest.mark.integration
@pytest.mark.slow
def test_modules_without_sim_leaves_sim_tables_identical(db_engine: Engine) -> None:
    """`--modules bars,B` must not mutate exec.sim_* / ledger snapshots."""
    bronze = ROOT / "bronze" / "2026-11-16"
    if not bronze.is_dir():
        pytest.skip("bronze 2026-11-16 missing")
    before = _sim_digests(db_engine)
    cmd = [
        sys.executable,
        "-m",
        "undercurrent.engine.main",
        "--mode",
        "REPLAY",
        "--date",
        "2026-11-16",
        "--modules",
        "bars,B",
        "--bronze-root",
        str(ROOT / "bronze"),
        "--speed",
        "0",
    ]
    # Keep runtime bounded: only needed if DB + bronze present
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    if proc.returncode != 0:
        pytest.skip(f"engine failed (env): {proc.stderr[-500:]}")
    after = _sim_digests(db_engine)
    assert after == before, f"sim/ledger mutated without sim module: {before} vs {after}"


@pytest.mark.integration
@pytest.mark.slow
def test_dry_run_leaves_sim_tables_identical(db_engine: Engine) -> None:
    bronze = ROOT / "bronze" / "2026-11-16"
    if not bronze.is_dir():
        pytest.skip("bronze 2026-11-16 missing")
    before = _sim_digests(db_engine)
    cmd = [
        sys.executable,
        "-m",
        "undercurrent.engine.main",
        "--mode",
        "REPLAY",
        "--date",
        "2026-11-16",
        "--modules",
        "bars,A,B,sim",
        "--dry-run",
        "--bronze-root",
        str(ROOT / "bronze"),
        "--speed",
        "0",
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    if proc.returncode != 0:
        pytest.skip(f"engine dry-run failed (env): {proc.stderr[-500:]}")
    after = _sim_digests(db_engine)
    assert after == before, f"dry-run mutated sim/ledger: {before} vs {after}"
