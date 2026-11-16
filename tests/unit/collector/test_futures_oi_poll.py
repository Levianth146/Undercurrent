"""F001: periodic fuStockDetail OI poll (ATO/LO/ATC), independent of stream health."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from undercurrent.collector.bronze_writer import BronzeWriter, read_bronze_file
from undercurrent.collector.dq_sink import DqSink
from undercurrent.collector.main import CollectorApp
from undercurrent.collector.session_phase import SessionPhaseBook
from undercurrent.common.clock import HCM
from undercurrent.common.settings import Settings


def test_fu_oi_poll_active_status_and_clock() -> None:
    book = SessionPhaseBook.from_yaml("configs/market_rules.yaml")
    weekday = datetime(2026, 11, 16, 10, 0, tzinfo=HCM)  # Monday CONT
    assert book.fu_oi_poll_active(weekday, fu_market_status="ATO") is True
    assert book.fu_oi_poll_active(weekday, fu_market_status="LO") is True
    assert book.fu_oi_poll_active(weekday, fu_market_status="ATC") is True
    assert book.fu_oi_poll_active(weekday, fu_market_status="BREAK") is False
    assert book.fu_oi_poll_active(weekday, fu_market_status=None) is True  # clock
    lunch = datetime(2026, 11, 16, 12, 0, tzinfo=HCM)
    assert book.fu_oi_poll_active(lunch, fu_market_status=None) is True  # 08:45–14:45
    assert book.fu_oi_poll_active(lunch, fu_market_status="BREAK") is False
    early = datetime(2026, 11, 16, 8, 0, tzinfo=HCM)
    assert book.fu_oi_poll_active(early, fu_market_status=None) is False
    weekend = datetime(2026, 11, 15, 10, 0, tzinfo=HCM)  # Sunday
    assert book.fu_oi_poll_active(weekend, fu_market_status=None) is False


@pytest.mark.asyncio
async def test_oi_poll_writes_futures_oi_bronze(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.market_rules_config = "configs/market_rules.yaml"
    settings.collector_health_path = str(tmp_path / "h.json")
    settings.futures_oi_poll_sec = 0.0
    app = CollectorApp(settings)
    app.dq = DqSink()
    app.writer = BronzeWriter(settings.bronze_dir)
    app._fu_market_status = "LO"
    monkeypatch.setattr(
        "undercurrent.collector.main.now_hcm",
        lambda: datetime(2026, 11, 16, 10, 5, tzinfo=HCM),
    )
    body = {
        "status": 1,
        "data": {"content": [{"symbol": "41I1GB000", "openInterest": 32845}]},
    }
    rest = MagicMock()
    rest.fu_stock_detail = AsyncMock(return_value=body)

    await app._oi_poll_tick(rest, "c-oi")
    app.writer.close()

    rest.fu_stock_detail.assert_awaited_once_with("FUVN30")
    files = list(Path(settings.bronze_dir).rglob("rest_snapshot-*.jsonl.zst"))  # noqa: ASYNC240
    assert files
    rows = read_bronze_file(files[0])
    assert rows[0]["payload_json"]["kind"] == "futures_oi"
    assert rows[0]["meta"]["reason"] == "oi_poll"
    assert rows[0]["payload_json"]["body"]["data"]["content"][0]["openInterest"] == 32845


@pytest.mark.asyncio
async def test_oi_poll_skipped_on_break(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.market_rules_config = "configs/market_rules.yaml"
    settings.collector_health_path = str(tmp_path / "h.json")
    settings.futures_oi_poll_sec = 0.0
    app = CollectorApp(settings)
    app.dq = DqSink()
    app._fu_market_status = "BREAK"
    monkeypatch.setattr(
        "undercurrent.collector.main.now_hcm",
        lambda: datetime(2026, 11, 16, 12, 0, tzinfo=HCM),
    )
    rest = MagicMock()
    rest.fu_stock_detail = AsyncMock(return_value={})
    await app._oi_poll_tick(rest, "c-oi")
    rest.fu_stock_detail.assert_not_called()


@pytest.mark.asyncio
async def test_oi_poll_rest_error_does_not_raise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.market_rules_config = "configs/market_rules.yaml"
    settings.collector_health_path = str(tmp_path / "h.json")
    settings.futures_oi_poll_sec = 0.0
    app = CollectorApp(settings)
    app.dq = DqSink()
    app._fu_market_status = "ATO"
    monkeypatch.setattr(
        "undercurrent.collector.main.now_hcm",
        lambda: datetime(2026, 11, 16, 8, 50, tzinfo=HCM),
    )
    rest = MagicMock()
    rest.fu_stock_detail = AsyncMock(side_effect=RuntimeError("boom"))
    await app._oi_poll_tick(rest, "c-oi")  # must not raise
    assert "REST_ERROR" in app.dq.recent_codes()
