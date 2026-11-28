"""Ingest side of CORPORATE_ACTION_REBASE: hold incomplete refetches, raise the DQ issue."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from structlog.testing import capture_logs
from tests.faults.test_ssi_corporate_action import (
    BEFORE,
    SimulatedCrash,
    backfill,
    crash_before_close,
    crash_before_rows,
    make_settings,
)
from tests.fixtures.ssi.rebase_client import EX_DATE, FACTOR, FIRST, RAW, RebaseClient
from tests.helpers.db_scratch import assert_not_dev_database

from undercurrent.collector.bronze_writer import BronzeWriter
from undercurrent.collector.ssi_backfill import append_bronze
from undercurrent.collector.ssi_planner import FetchWindow, WindowReason
from undercurrent.collector.ssi_rebase import read_markers
from undercurrent.cycle.runner import rebase_problems
from undercurrent.store.pipeline import run_pipeline

_CHECK_DAY = date(2026, 2, 2)  # older than the overlap windows


@pytest.fixture
def clean_db(db_engine: Engine, test_database: str) -> Iterator[Engine]:
    def _wipe() -> None:
        with db_engine.begin() as conn:
            assert_not_dev_database(conn)
            for table in ("ref.daily_bar", "ref.instrument"):
                conn.execute(text(f"DELETE FROM {table} WHERE symbol = 'AAA'"))
            conn.execute(text("DELETE FROM ops.dq_issue WHERE symbol = 'AAA'"))

    _wipe()
    yield db_engine
    _wipe()


def _ingest_all(bronze: Path) -> None:
    for day in sorted(p.name for p in bronze.iterdir() if (p / "SSI").is_dir()):
        code, _state, _issues = run_pipeline(
            session_date=day, bronze_root=bronze, provider="ssi"
        )
        assert code == 0


def _delete_markers(bronze: Path) -> None:
    for marker in bronze.rglob("ssi_rebase-*"):
        marker.unlink()


def _close(engine: Engine, day: date) -> float | None:
    with engine.connect() as conn:
        px = conn.execute(
            text("SELECT close_px FROM ref.daily_bar WHERE symbol='AAA' AND session_date=:d"),
            {"d": day},
        ).scalar()
    return None if px is None else float(px)


def _issues(engine: Engine) -> list[tuple[str, str, dict]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT severity, source, details FROM ops.dq_issue "
                "WHERE symbol='AAA' AND issue_type='CORPORATE_ACTION_REBASE'"
            )
        ).fetchall()
    return [
        (r[0], r[1], r[2] if isinstance(r[2], dict) else json.loads(r[2])) for r in rows
    ]


@pytest.mark.asyncio
async def test_committed_rebase_applies_whole_history_and_warns(
    tmp_path: Path, clean_db: Engine
) -> None:
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    await backfill(settings, RebaseClient(), BEFORE)
    _ingest_all(bronze)
    assert _issues(clean_db) == []
    await backfill(settings, RebaseClient(rebased=True), EX_DATE)
    _ingest_all(bronze)
    for day in (FIRST, _CHECK_DAY, BEFORE):
        assert _close(clean_db, day) == pytest.approx(RAW[day][0] * FACTOR, abs=0.006)
    assert _close(clean_db, EX_DATE) == RAW[EX_DATE][0]
    [(severity, source, details)] = _issues(clean_db)
    assert (severity, source) == ("WARN", "ssi_daily")
    assert details["status"] == "applied"
    assert details["factor"] == pytest.approx(FACTOR, abs=1e-5)
    assert details["first_date"] == FIRST.isoformat()


@pytest.mark.asyncio
async def test_partial_refetch_changes_no_stored_row(tmp_path: Path, clean_db: Engine) -> None:
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    await backfill(settings, RebaseClient(), BEFORE)
    _ingest_all(bronze)
    await backfill(settings, RebaseClient(rebased=True, fail_from=FIRST), EX_DATE)
    _ingest_all(bronze)
    for day in (FIRST, _CHECK_DAY, BEFORE - timedelta(days=1), BEFORE):
        assert _close(clean_db, day) == RAW[day][0], day
    assert _close(clean_db, EX_DATE) is None
    [(severity, _source, details)] = _issues(clean_db)
    assert severity == "WARN"
    assert details["status"] == "held"


@pytest.mark.asyncio
async def test_rewritten_rows_without_markers_still_warn(
    tmp_path: Path, clean_db: Engine
) -> None:
    """Bronze written before this feature (as on 2026-11-27): ingest detects it itself."""
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    await backfill(settings, RebaseClient(), BEFORE)
    _ingest_all(bronze)
    await backfill(settings, RebaseClient(rebased=True), EX_DATE)
    _delete_markers(bronze)
    _ingest_all(bronze)
    [(severity, _source, details)] = _issues(clean_db)
    assert severity == "WARN"
    assert details["status"] == "observed"


@pytest.mark.asyncio
async def test_one_rewritten_close_is_only_a_warning(tmp_path: Path, clean_db: Engine) -> None:
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    await backfill(settings, RebaseClient(), BEFORE)
    _ingest_all(bronze)
    day = BEFORE - timedelta(days=1)
    await backfill(settings, RebaseClient(correct_day=day), BEFORE)
    with capture_logs() as logs:
        _ingest_all(bronze)
    warned = [e for e in logs if e["event"] == "ssi_close_corrected"]
    assert [(e["log_level"], e["symbol"], e["bar_date"]) for e in warned] == [
        ("warning", "AAA", day.isoformat())
    ]
    assert _close(clean_db, day) == RAW[day][0] - 500
    assert _issues(clean_db) == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "crash", [crash_before_rows, crash_before_close], ids=["before_rows", "before_close"]
)
async def test_ingest_after_crash_changes_no_history_and_warns(
    tmp_path: Path, clean_db: Engine, crash
) -> None:
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    await backfill(settings, RebaseClient(), BEFORE)
    with pytest.MonkeyPatch.context() as mp, pytest.raises(SimulatedCrash):
        crash(mp)
        await backfill(settings, RebaseClient(rebased=True), EX_DATE)
    # Fresh database: rows fetched before the marker opened still load.
    _ingest_all(bronze)
    for day in (FIRST, _CHECK_DAY, BEFORE):
        assert _close(clean_db, day) == RAW[day][0], day
    assert _close(clean_db, EX_DATE) is None
    [(severity, _source, details)] = _issues(clean_db)
    assert (severity, details["status"]) == ("WARN", "held")
    assert rebase_problems(bronze)


@pytest.mark.asyncio
async def test_open_marker_refuses_a_later_connection_on_a_later_day(
    tmp_path: Path, clean_db: Engine
) -> None:
    """Rows from a run that wrote no marker of its own cannot change an open symbol."""
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    await backfill(settings, RebaseClient(), BEFORE)
    with pytest.MonkeyPatch.context() as mp, pytest.raises(SimulatedCrash):
        crash_before_rows(mp)
        await backfill(settings, RebaseClient(rebased=True), EX_DATE)
    _ingest_all(bronze)
    with clean_db.begin() as conn:
        assert_not_dev_database(conn)
        conn.execute(text("DELETE FROM ops.dq_issue WHERE symbol = 'AAA'"))
    begin_day = date.fromisoformat(read_markers(bronze)[0]["recv_ts"][:10])
    later = begin_day + timedelta(days=1)
    start = BEFORE - timedelta(days=6)
    payload = await RebaseClient(rebased=True).get_securities_summary_historical(
        "AAA", start, EX_DATE
    )
    append_bronze(
        BronzeWriter(bronze),
        conn_id="other-run",
        window=FetchWindow("AAA", "equity", start, EX_DATE, WindowReason.OVERLAP),
        payload=payload,
        session_date=later,
    )
    code, _state, _found = run_pipeline(
        session_date=later.isoformat(), bronze_root=bronze, provider="ssi"
    )
    assert code == 0
    assert _close(clean_db, BEFORE) == RAW[BEFORE][0]
    assert _close(clean_db, EX_DATE) is None
    [(severity, _source, details)] = _issues(clean_db)
    assert (severity, details["status"]) == ("WARN", "held")
