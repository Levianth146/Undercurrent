from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from tests.fixtures.ssi.fake_client import FakeAuthBackend, FakeSsiClient

from undercurrent.collector.ssi_backfill import (
    EXIT_AUTH,
    EXIT_PARTIAL,
    EXIT_SYSTEMIC,
    run_backfill,
)
from undercurrent.common.settings import Settings
from undercurrent.providers.ssi.auth import SsiAuth


def _settings(tmp_path: Path) -> Settings:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.universe_config = str(tmp_path / "u.yaml")
    settings.market_rules_config = "configs/market_rules.yaml"
    settings.ssi_report_dir = str(tmp_path / "reports" / "ssi")
    Path(settings.universe_config).write_text(  # noqa: ASYNC240
        "indices: []\nextra_equities: []\n", encoding="utf-8"
    )
    return settings


@pytest.mark.asyncio
async def test_partial_continues(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    client = FakeSsiClient(constituents=["AAA", "BBB"], fail_symbols={"AAA"})
    code = await run_backfill(
        settings=settings,
        client=client,
        days=40,
        until=date(2026, 2, 15),
        skip_indexes=True,
        symbols=["AAA", "BBB"],
    )
    assert code == EXIT_PARTIAL
    manifest = tmp_path / "bronze" / "_manifests" / "ssi_daily.json"
    assert manifest.is_file()


@pytest.mark.asyncio
async def test_systemic_three_consecutive(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    client = FakeSsiClient(
        constituents=["A", "B", "C", "D"],
        fail_symbols={"A", "B", "C"},
    )
    # Snapshot empty; after run bronze for D should not exist if aborted at C
    code = await run_backfill(
        settings=settings,
        client=client,
        days=40,
        until=date(2026, 2, 15),
        skip_indexes=True,
        symbols=["A", "B", "C", "D"],
    )
    assert code == EXIT_SYSTEMIC


@pytest.mark.asyncio
async def test_auth_exit(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    client = FakeSsiClient(constituents=["AAA"])
    auth = SsiAuth(
        settings,
        backend=FakeAuthBackend(cached=None, refresh_ok=False, otp_ok=False),
    )
    code = await run_backfill(
        settings=settings,
        client=client,
        days=40,
        until=date(2026, 2, 15),
        skip_indexes=True,
        symbols=["AAA"],
        auth=auth,
    )
    assert code == EXIT_AUTH


@pytest.mark.asyncio
async def test_flush_does_not_rewrite_prior_bronze(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    client = FakeSsiClient(constituents=["OK"])
    await run_backfill(
        settings=settings,
        client=client,
        days=40,
        until=date(2026, 2, 15),
        skip_indexes=True,
        symbols=["OK"],
    )
    bronze_files = list((tmp_path / "bronze").rglob("ssi_*.jsonl.zst"))
    assert bronze_files
    before = {p: p.read_bytes() for p in bronze_files}
    client2 = FakeSsiClient(constituents=["OK", "A", "B", "C"], fail_symbols={"A", "B", "C"})
    code = await run_backfill(
        settings=settings,
        client=client2,
        days=40,
        until=date(2026, 2, 15),
        skip_indexes=True,
        symbols=["A", "B", "C"],
    )
    assert code == EXIT_SYSTEMIC
    for p, data in before.items():
        assert p.read_bytes().startswith(data)
