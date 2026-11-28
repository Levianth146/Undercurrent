"""Fault: SSI rewrites price history after a corporate action (backfill side)."""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path

import pytest
from tests.fixtures.ssi.rebase_client import EX_DATE, FACTOR, FIRST, RebaseClient

from undercurrent.collector import ssi_backfill
from undercurrent.collector.bronze_writer import read_bronze_file
from undercurrent.collector.ssi_backfill import (
    EXIT_AUTH,
    EXIT_OK,
    EXIT_PARTIAL,
    EXIT_USAGE,
    run_backfill,
)
from undercurrent.collector.ssi_rebase import (
    RebaseGate,
    accepted_records,
    load_pending,
    pending_path,
    read_markers,
)
from undercurrent.common.settings import Settings
from undercurrent.cycle.runner import rebase_problems
from undercurrent.providers.ssi.auth import AuthError

BEFORE = EX_DATE - timedelta(days=1)


def make_settings(tmp_path: Path) -> Settings:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.universe_config = str(tmp_path / "u.yaml")
    settings.market_rules_config = "configs/market_rules.yaml"
    settings.ssi_report_dir = str(tmp_path / "reports" / "ssi")
    Path(settings.universe_config).write_text(
        "indices: []\nextra_equities: []\n", encoding="utf-8"
    )
    return settings


async def backfill(settings: Settings, client: RebaseClient, until: date, **kw) -> int:
    return await run_backfill(
        settings=settings,
        client=client,
        days=(until - FIRST).days + 1,
        until=until,
        skip_indexes=True,
        symbols=kw.pop("symbols", ["AAA"]),
        **kw,
    )


def _sizes(root: Path) -> dict[Path, int]:
    return {p: p.stat().st_size for p in root.rglob("*") if p.is_file()}


def _full_calls(client: RebaseClient) -> list[date]:
    return [c[2] for c in client.calls if c[2] == FIRST and (c[3] - c[2]).days > 8]


def _phases(bronze: Path) -> list[str]:
    return [m["phase"] for m in read_markers(bronze)]


def _daily_records(bronze: Path) -> list[dict]:
    return [r for p in sorted(bronze.rglob("ssi_daily-*")) for r in read_bronze_file(p)]


def _held(bronze: Path) -> list[dict]:
    """Raw daily records that ingest would refuse."""
    records = _daily_records(bronze)
    accepted = accepted_records(records, RebaseGate(read_markers(bronze)))
    return [r for r in records if r not in accepted]


class SimulatedCrash(BaseException):
    """Process death: not an Exception, so no handler in the backfill sees it."""


def crash_before_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    """Die at the first bronze row write of the next run."""

    def _die(*_args: object, **_kwargs: object) -> None:
        raise SimulatedCrash

    monkeypatch.setattr(ssi_backfill, "append_bronze", _die)


def crash_before_close(monkeypatch: pytest.MonkeyPatch) -> None:
    """Die when the rows are written and the marker is about to be closed."""
    real = ssi_backfill.append_marker

    def _append(*args: object, **kwargs: object) -> None:
        if kwargs.get("phase") == "commit":
            raise SimulatedCrash
        real(*args, **kwargs)

    monkeypatch.setattr(ssi_backfill, "append_marker", _append)


@pytest.mark.asyncio
async def test_rebase_fetches_full_history_in_the_same_run(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    assert await backfill(settings, RebaseClient(), BEFORE) == EXIT_OK
    client = RebaseClient(rebased=True)
    assert await backfill(settings, client, EX_DATE) == EXIT_OK
    assert _full_calls(client)
    assert _phases(bronze) == ["begin", "commit"]
    begin = read_markers(bronze)[0]
    assert begin["symbol"] == "AAA"
    assert abs(begin["factor"] - FACTOR) < 1e-5
    assert load_pending(bronze) == {}
    assert _held(bronze) == []


@pytest.mark.asyncio
async def test_unrewritten_history_after_ex_date_is_held(tmp_path: Path) -> None:
    """Reference-price backup check: SSI has not rewritten history yet → stay pending."""
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    await backfill(settings, RebaseClient(), BEFORE)
    assert await backfill(settings, RebaseClient(rebased=False), EX_DATE) == EXIT_PARTIAL
    assert "AAA" in load_pending(bronze)
    assert "basis break" in load_pending(bronze)["AAA"]["failure"]
    assert _phases(bronze) == ["begin"]


@pytest.mark.asyncio
async def test_one_row_correction_does_not_refetch(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    await backfill(settings, RebaseClient(), BEFORE)
    client = RebaseClient(correct_day=BEFORE - timedelta(days=1))
    assert await backfill(settings, client, BEFORE) == EXIT_OK
    assert not _full_calls(client)
    assert read_markers(Path(settings.bronze_dir)) == []


@pytest.mark.asyncio
async def test_one_tick_reference_noise_does_not_refetch(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    day = EX_DATE - timedelta(days=2)  # Monday 2026-03-09, new in the second run
    await backfill(settings, RebaseClient(), day - timedelta(days=3))
    client = RebaseClient(reference_noise_day=day)
    assert await backfill(settings, client, day) == EXIT_OK
    assert not _full_calls(client)
    assert load_pending(Path(settings.bronze_dir)) == {}


@pytest.mark.asyncio
async def test_late_published_session_is_not_a_reference_gap(tmp_path: Path) -> None:
    """2026-11-18: SSI returned the 18th before the 17th; two sessions ≠ one gap."""
    settings = make_settings(tmp_path)
    late = date(2026, 3, 3)  # Tuesday; 2026-03-04's reference follows its close
    await backfill(settings, RebaseClient(step=200), late - timedelta(days=1))
    # 200 VND a session ≈ 0.4%: above the limit if two sessions are read as one.
    client = RebaseClient(unpublished_day=late, step=200)
    assert await backfill(settings, client, late + timedelta(days=1)) == EXIT_OK
    assert not _full_calls(client)
    assert load_pending(Path(settings.bronze_dir)) == {}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "fault", [{"fail_from": FIRST}, {"drop_day": date(2026, 1, 20)}],
    ids=["window_fails", "stored_date_missing"],
)
async def test_partial_refetch_stays_pending_then_recovers(tmp_path: Path, fault) -> None:
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    await backfill(settings, RebaseClient(), BEFORE)
    assert await backfill(settings, RebaseClient(rebased=True, **fault), EX_DATE) == EXIT_PARTIAL
    assert "AAA" in load_pending(bronze)
    assert _phases(bronze) == ["begin"]
    assert {r["key"] for r in _held(bronze)} == {"AAA"}
    # Next ordinary run: pending symbol gets full history again and commits.
    client = RebaseClient(rebased=True)
    assert await backfill(settings, client, EX_DATE) == EXIT_OK
    assert _full_calls(client)
    assert load_pending(bronze) == {}
    assert _phases(bronze) == ["begin", "begin", "commit"]


@pytest.mark.asyncio
async def test_forced_full_history_for_one_symbol(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    await backfill(settings, RebaseClient(), BEFORE)
    client = RebaseClient()
    code = await backfill(settings, client, BEFORE, symbols=None, full_history="AAA")
    assert code == EXIT_OK
    assert {c[1] for c in client.calls} == {"AAA"}
    assert min(c[2] for c in client.calls) == FIRST
    assert max(c[3] for c in client.calls) == BEFORE
    assert _phases(Path(settings.bronze_dir)) == ["begin", "commit"]


@pytest.mark.asyncio
async def test_forced_full_history_dry_run_plans_without_writing(tmp_path: Path, capsys) -> None:
    settings = make_settings(tmp_path)
    await backfill(settings, RebaseClient(), BEFORE)
    bronze = Path(settings.bronze_dir)
    files = _sizes(bronze)
    client = RebaseClient()
    code = await backfill(settings, client, BEFORE, full_history="AAA", dry_run=True)
    assert code == EXIT_OK
    assert client.calls == []
    assert f"from={FIRST}" in capsys.readouterr().out
    assert _sizes(bronze) == files


@pytest.mark.asyncio
async def test_forced_full_history_needs_stored_history(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    code = await backfill(settings, RebaseClient(), BEFORE, full_history="AAA")
    assert code == EXIT_USAGE


@pytest.mark.asyncio
async def test_marker_is_on_disk_before_the_first_changed_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = make_settings(tmp_path)
    await backfill(settings, RebaseClient(), BEFORE)
    events: list[str] = []
    real_row, real_marker, real_fsync = (
        ssi_backfill.append_bronze,
        ssi_backfill.append_marker,
        os.fsync,
    )

    def _row(*args: object, **kwargs: object) -> Path:
        events.append("row")
        return real_row(*args, **kwargs)

    def _marker(*args: object, **kwargs: object) -> None:
        events.append(str(kwargs["phase"]))
        real_marker(*args, **kwargs)

    def _fsync(fd: int) -> None:
        events.append("fsync")
        real_fsync(fd)

    monkeypatch.setattr(ssi_backfill, "append_bronze", _row)
    monkeypatch.setattr(ssi_backfill, "append_marker", _marker)
    monkeypatch.setattr(os, "fsync", _fsync)
    assert await backfill(settings, RebaseClient(rebased=True), EX_DATE) == EXIT_OK
    first_row = events.index("row")
    assert events.index("begin") < first_row
    assert "fsync" in events[events.index("begin") : first_row]
    # The close is also durable, and comes after the last row.
    last_row = len(events) - 1 - events[::-1].index("row")
    assert events.index("commit") > last_row
    assert "fsync" in events[events.index("commit") :]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "crash", [crash_before_rows, crash_before_close], ids=["before_rows", "before_close"]
)
@pytest.mark.parametrize("manifest_lost", [False, True], ids=["manifest", "no_manifest"])
async def test_crash_leaves_marker_open_then_next_run_recovers(
    tmp_path: Path, crash, manifest_lost: bool
) -> None:
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    await backfill(settings, RebaseClient(), BEFORE)
    before = _daily_records(bronze)
    with pytest.MonkeyPatch.context() as mp, pytest.raises(SimulatedCrash):
        crash(mp)
        await backfill(settings, RebaseClient(rebased=True), EX_DATE)
    assert _phases(bronze) == ["begin"]
    written = [r for r in _daily_records(bronze) if r not in before]
    assert bool(written) is (crash is crash_before_close)
    assert _held(bronze) == written  # earlier history stays accepted
    if manifest_lost:  # the bronze marker alone must keep the symbol pending
        pending_path(bronze).unlink(missing_ok=True)
    [problem] = rebase_problems(bronze)
    assert problem.startswith("ssi_rebase_pending AAA:")
    client = RebaseClient(rebased=True)
    assert await backfill(settings, client, EX_DATE) == EXIT_OK
    assert _full_calls(client)
    assert _phases(bronze) == ["begin", "begin", "commit"]
    assert rebase_problems(bronze) == []
    assert _held(bronze) == written  # the dead attempt is never applied


class _AuthDiesAfterFirstCall(RebaseClient):
    async def get_securities_summary_historical(self, symbol, from_d, to_d):
        if self.calls:
            raise AuthError("AUTH")
        return await super().get_securities_summary_historical(symbol, from_d, to_d)


@pytest.mark.asyncio
async def test_auth_failure_mid_symbol_keeps_fetched_rows_under_a_marker(
    tmp_path: Path,
) -> None:
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    await backfill(settings, RebaseClient(), BEFORE)
    n_before = len(_daily_records(bronze))
    client = _AuthDiesAfterFirstCall(rebased=True)
    assert await backfill(settings, client, EX_DATE) == EXIT_AUTH
    assert len(_daily_records(bronze)) == n_before + 1  # raw is never dropped
    assert _phases(bronze) == ["begin"]
    assert len(_held(bronze)) == 1


@pytest.mark.asyncio
async def test_detector_error_still_writes_raw_rows_and_holds_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = make_settings(tmp_path)
    bronze = Path(settings.bronze_dir)
    await backfill(settings, RebaseClient(), BEFORE)
    n_before = len(_daily_records(bronze))

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise ValueError("malformed row")

    monkeypatch.setattr(ssi_backfill, "detect", _boom)
    monkeypatch.setattr(ssi_backfill, "full_history_failure", _boom)
    assert await backfill(settings, RebaseClient(rebased=True), EX_DATE) == EXIT_PARTIAL
    assert len(_daily_records(bronze)) > n_before
    assert _phases(bronze) == ["begin"]
    assert read_markers(bronze)[0]["reason"] == "check_failed"
    assert "ValueError" in load_pending(bronze)["AAA"]["failure"]
