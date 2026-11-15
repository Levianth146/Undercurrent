from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from tests.fixtures.ssi.fake_client import FakeSsiClient

from undercurrent.collector.ssi_backfill import EXIT_OK, run_backfill
from undercurrent.common.settings import Settings


@pytest.mark.asyncio
async def test_second_run_only_overlap(tmp_path: Path) -> None:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.universe_config = str(tmp_path / "u.yaml")
    settings.market_rules_config = "configs/market_rules.yaml"
    settings.ssi_report_dir = str(tmp_path / "reports" / "ssi")
    Path(settings.universe_config).write_text(  # noqa: ASYNC240
        "indices: [VN30]\nextra_equities: []\n", encoding="utf-8"
    )
    client = FakeSsiClient(constituents=["AAA"])
    until = date(2026, 3, 1)
    code1 = await run_backfill(
        settings=settings,
        client=client,
        days=90,
        until=until,
        skip_indexes=True,
        symbols=["AAA"],
    )
    assert code1 == EXIT_OK
    n1 = len(client.calls)
    client2 = FakeSsiClient(constituents=["AAA"])
    code2 = await run_backfill(
        settings=settings,
        client=client2,
        days=90,
        until=until,
        skip_indexes=True,
        symbols=["AAA"],
    )
    assert code2 == EXIT_OK
    assert len(client2.calls) < n1
    assert len(client2.calls) >= 1
