from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from tests.fixtures.ssi.fake_client import FakeSsiClient

from undercurrent.collector.ssi_backfill import EXIT_OK, run_backfill
from undercurrent.common.settings import Settings


@pytest.mark.asyncio
async def test_report_only(tmp_path: Path) -> None:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.universe_config = str(tmp_path / "u.yaml")
    settings.market_rules_config = "configs/market_rules.yaml"
    settings.ssi_report_dir = str(tmp_path / "reports" / "ssi")
    Path(settings.universe_config).write_text(  # noqa: ASYNC240
        "indices: [VN30]\nextra_equities: []\n", encoding="utf-8"
    )
    code = await run_backfill(
        settings=settings,
        client=FakeSsiClient(),
        days=30,
        until=date(2026, 2, 1),
        report_only=True,
    )
    assert code == EXIT_OK
    report_dir = Path(settings.ssi_report_dir)
    reports = list(report_dir.glob("backfill-*-*-*.md"))  # noqa: ASYNC240
    assert len(reports) == 1
    assert reports[0].name.startswith("backfill-")
    body = reports[0].read_text(encoding="utf-8")
    assert "## Scope" in body
    assert not list(Path("reports/ssi").glob("backfill-2026-02-*.md"))  # noqa: ASYNC240
