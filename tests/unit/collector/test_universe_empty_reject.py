from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest

from undercurrent.collector.dq_sink import DqSink
from undercurrent.collector.main import CollectorApp
from undercurrent.collector.session_phase import SessionPhaseBook
from undercurrent.collector.universe import FutureContract, WatchedUniverse
from undercurrent.common.settings import Settings

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _app(tmp_path: Path) -> CollectorApp:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.universe_config = "configs/universe.yaml"
    settings.market_rules_config = "configs/market_rules.yaml"
    settings.neo_type_ids_config = "configs/neo_type_ids.yaml"
    settings.collector_health_path = str(tmp_path / "health.json")
    app = CollectorApp(settings)
    app.dq = DqSink()
    app.phases = SessionPhaseBook.from_yaml(settings.market_rules_config)
    app.universe = WatchedUniverse(
        equities=["HPG", "SSI"],
        futures=[
            FutureContract(code="41I1GB000", last_trading_date=date(2026, 12, 1))
        ],
        resolved_at=datetime(2026, 11, 16, 8, 0, tzinfo=HCM),
    )
    app._universe_day = date(2026, 11, 16)
    app.coverage.expected_equity_keys = set(app.universe.equities)
    app.coverage.expected_futures_keys = set(app.universe.futures_codes)
    return app


@pytest.mark.asyncio
async def test_empty_universe_refresh_keeps_previous(tmp_path: Path) -> None:
    app = _app(tmp_path)
    empty = WatchedUniverse(equities=[], futures=[], resolved_at=None)
    stream = MagicMock()
    stream.unsubscribe = AsyncMock()
    stream.subscribe = AsyncMock()
    rest = MagicMock()

    async def fake_resolve(*_a: object, **_k: object) -> WatchedUniverse:
        return empty

    import undercurrent.collector.main as main_mod

    monkey = pytest.MonkeyPatch()
    monkey.setattr(main_mod, "resolve_universe", fake_resolve)
    try:
        now = datetime(2026, 11, 16, 8, 45, tzinfo=HCM)  # Monday after 08:30
        await app._maybe_refresh_universe(rest, stream, "c1", now)
    finally:
        monkey.undo()
        app.writer.flush()
        app.writer.close()

    assert app.universe is not None
    assert app.universe.equities == ["HPG", "SSI"]
    stream.unsubscribe.assert_not_awaited()
    assert "UNIVERSE_EMPTY_REJECTED" in app.dq.recent_codes()

    # Item 9 / F001 — empty-reject branch still emits full kept universe for F003 readers
    import json

    import zstandard as zstd

    bronze = Path(app.settings.bronze_dir)
    conn_files = list(bronze.rglob("_conn*.jsonl*"))  # noqa: ASYNC240
    assert conn_files
    found_universe = False
    for fp in conn_files:
        raw = zstd.ZstdDecompressor().decompress(fp.read_bytes())  # noqa: ASYNC240
        for line in raw.splitlines():
            obj = json.loads(line)
            payload = obj.get("payload_json") or obj.get("payload") or {}
            if payload.get("event") == "universe":
                detail = payload.get("detail") or {}
                assert "HPG" in detail.get("equities", [])
                assert "41I1GB000" in detail.get("futures", [])
                found_universe = True
    assert found_universe


def test_refresh_skipped_before_0830_and_weekend(tmp_path: Path) -> None:
    app = _app(tmp_path)
    early = datetime(2026, 11, 16, 8, 0, tzinfo=HCM)
    assert app._should_refresh_universe(early) is False
    sunday = datetime(2026, 11, 15, 10, 0, tzinfo=HCM)
    assert app._should_refresh_universe(sunday) is False
    ok = datetime(2026, 11, 16, 8, 30, tzinfo=HCM)
    assert app._should_refresh_universe(ok) is True
