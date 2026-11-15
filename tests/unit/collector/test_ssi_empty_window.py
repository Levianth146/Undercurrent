from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from tests.fixtures.ssi.fake_client import FakeSsiClient

from undercurrent.collector.ssi_backfill import EXIT_OK, run_backfill
from undercurrent.collector.ssi_manifest import CoverageManifest, default_manifest_path
from undercurrent.common.settings import Settings


@pytest.mark.asyncio
async def test_empty_window_still_covered_and_reported(tmp_path: Path) -> None:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.universe_config = str(tmp_path / "u.yaml")
    settings.market_rules_config = "configs/market_rules.yaml"
    settings.ssi_report_dir = str(tmp_path / "reports" / "ssi")
    Path(settings.universe_config).write_text(  # noqa: ASYNC240
        "indices: []\nextra_equities: []\n", encoding="utf-8"
    )
    client = FakeSsiClient(constituents=[], empty_symbols={"EMPTY"})
    until = date(2026, 1, 10)
    code = await run_backfill(
        settings=settings,
        client=client,
        days=5,
        until=until,
        skip_indexes=True,
        symbols=["EMPTY"],
    )
    assert code == EXIT_OK
    manifest = CoverageManifest.load(default_manifest_path(Path(settings.bronze_dir)))
    assert "EMPTY" in manifest.symbols
    assert manifest.covered_ranges("EMPTY")
    report_dir = Path(settings.ssi_report_dir)
    reports = list(report_dir.glob("backfill-*-*-*.md"))  # noqa: ASYNC240
    assert len(reports) == 1
    body = reports[0].read_text(encoding="utf-8")
    assert "## Scope" in body
    assert "EMPTY" in body
    assert "EMPTY_WINDOW" in body
    repo_reports = Path("reports/ssi")
    assert not list(repo_reports.glob(f"backfill-{until.isoformat()}*.md"))  # noqa: ASYNC240
