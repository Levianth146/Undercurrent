from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from tests.fixtures.ssi.fake_client import FakeSsiClient

from undercurrent.collector.ssi_backfill import EXIT_OK, run_backfill
from undercurrent.common.settings import Settings


@pytest.mark.asyncio
async def test_dry_run_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.universe_config = str(tmp_path / "u.yaml")
    settings.ssi_report_dir = str(tmp_path / "reports" / "ssi")
    Path(settings.universe_config).write_text(  # noqa: ASYNC240
        "indices: [VN30]\nextra_equities: []\n", encoding="utf-8"
    )
    client = FakeSsiClient(constituents=["AAA"])
    code = await run_backfill(
        settings=settings,
        client=client,
        days=60,
        until=date(2026, 3, 1),
        dry_run=True,
        skip_indexes=True,
    )
    assert code == EXIT_OK
    out = capsys.readouterr().out
    assert "equities unknown offline; using config/bronze universe" in out
    assert "get_securities_summary_historical" in out
    assert "reason=OK" in out
    bronze = tmp_path / "bronze"
    assert not bronze.exists() or not any(bronze.iterdir())
    assert not (tmp_path / "bronze" / "_manifests" / "ssi_daily.json").exists()
