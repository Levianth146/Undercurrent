"""F001: `_conn` event=universe with full equities/futures/indices lists."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest

from undercurrent.collector.bronze_writer import BronzeWriter, read_bronze_file
from undercurrent.collector.dq_sink import DqSink
from undercurrent.collector.main import CollectorApp, _emit_full_universe
from undercurrent.collector.session_phase import SessionPhaseBook
from undercurrent.collector.universe import (
    FutureContract,
    WatchedUniverse,
    full_universe_detail,
)
from undercurrent.common.settings import Settings

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_full_universe_detail_shape() -> None:
    u = WatchedUniverse(
        equities=["FPT", "HPG"],
        indices=["VNINDEX", "VN30"],
        futures=[
            FutureContract(code="41I1GB000", last_trading_date=date(2026, 12, 1)),
            FutureContract(code="41I1GC000", last_trading_date=date(2027, 1, 1)),
        ],
    )
    d = full_universe_detail(u)
    assert d == {
        "equities": ["FPT", "HPG"],
        "futures": ["41I1GB000", "41I1GC000"],
        "indices": ["VNINDEX", "VN30"],
        "source": "NEO",
    }


def test_emit_full_universe_writes_conn_event(tmp_path: Path) -> None:
    writer = BronzeWriter(tmp_path)
    u = WatchedUniverse(
        equities=["SSI"],
        futures=[FutureContract(code="41I1GB000", last_trading_date=date(2026, 12, 1))],
    )
    _emit_full_universe(writer, conn_id="boot", universe=u)
    writer.flush()
    writer.close()
    rows = read_bronze_file(next(tmp_path.rglob("_conn-*.jsonl.zst")))
    assert rows[0]["payload_json"]["event"] == "universe"
    detail = rows[0]["payload_json"]["detail"]
    assert detail["equities"] == ["SSI"]
    assert detail["futures"] == ["41I1GB000"]
    assert detail["indices"] == ["VNINDEX", "VN30"]
    assert detail["source"] == "NEO"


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
    app.writer = BronzeWriter(Path(settings.bronze_dir))
    app.universe = WatchedUniverse(
        equities=["HPG", "SSI"],
        futures=[
            FutureContract(code="41I1GB000", last_trading_date=date(2026, 12, 1))
        ],
        resolved_at=datetime(2026, 11, 16, 8, 0, tzinfo=HCM),
    )
    app._universe_day = date(2026, 11, 15)  # force refresh on 11-16 after 08:30
    app.coverage.expected_equity_keys = set(app.universe.equities)
    app.coverage.expected_futures_keys = set(app.universe.futures_codes)
    return app


def _conn_events(bronze: Path) -> list[dict]:
    paths = list(bronze.rglob("_conn-*.jsonl.zst"))
    if not paths:
        return []
    rows = read_bronze_file(paths[0])
    return [r["payload_json"] for r in rows if isinstance(r.get("payload_json"), dict)]


@pytest.mark.asyncio
async def test_refresh_emits_full_universe_and_diff(tmp_path: Path) -> None:
    app = _app(tmp_path)
    new_u = WatchedUniverse(
        equities=["HPG", "SSI", "FPT"],
        futures=[
            FutureContract(code="41I1GB000", last_trading_date=date(2026, 12, 1))
        ],
        resolved_at=datetime(2026, 11, 16, 8, 45, tzinfo=HCM),
    )
    stream = MagicMock()
    stream.unsubscribe = AsyncMock()
    stream.subscribe = AsyncMock()
    rest = MagicMock()

    async def fake_resolve(*_a: object, **_k: object) -> WatchedUniverse:
        return new_u

    import undercurrent.collector.main as main_mod

    monkey = pytest.MonkeyPatch()
    monkey.setattr(main_mod, "resolve_universe", fake_resolve)
    try:
        now = datetime(2026, 11, 16, 8, 45, tzinfo=HCM)
        await app._maybe_refresh_universe(rest, stream, "c1", now)
    finally:
        monkey.undo()
        app.writer.flush()
        app.writer.close()

    events = _conn_events(Path(app.settings.bronze_dir))
    kinds = [e["event"] for e in events]
    assert "universe_refresh" in kinds
    assert "universe" in kinds
    full = next(e for e in events if e["event"] == "universe")
    assert full["detail"]["equities"] == ["HPG", "SSI", "FPT"]
    assert full["detail"]["futures"] == ["41I1GB000"]
    assert full["detail"]["source"] == "NEO"
    diff = next(e for e in events if e["event"] == "universe_refresh")
    assert "FPT" in diff["detail"]["equities_added"]


@pytest.mark.asyncio
async def test_refresh_no_diff_still_emits_full_universe(tmp_path: Path) -> None:
    app = _app(tmp_path)
    # Same membership → no universe_refresh, but full universe still written
    same = WatchedUniverse(
        equities=["HPG", "SSI"],
        futures=[
            FutureContract(code="41I1GB000", last_trading_date=date(2026, 12, 1))
        ],
        resolved_at=datetime(2026, 11, 16, 8, 45, tzinfo=HCM),
    )
    stream = MagicMock()
    stream.unsubscribe = AsyncMock()
    stream.subscribe = AsyncMock()
    rest = MagicMock()

    async def fake_resolve(*_a: object, **_k: object) -> WatchedUniverse:
        return same

    import undercurrent.collector.main as main_mod

    monkey = pytest.MonkeyPatch()
    monkey.setattr(main_mod, "resolve_universe", fake_resolve)
    try:
        await app._maybe_refresh_universe(
            rest, stream, "c1", datetime(2026, 11, 16, 8, 45, tzinfo=HCM)
        )
    finally:
        monkey.undo()
        app.writer.flush()
        app.writer.close()

    events = _conn_events(Path(app.settings.bronze_dir))
    kinds = [e["event"] for e in events]
    assert "universe" in kinds
    assert "universe_refresh" not in kinds
    stream.subscribe.assert_not_awaited()


@pytest.mark.asyncio
async def test_empty_refresh_emits_kept_universe(tmp_path: Path) -> None:
    """F001 review: UNIVERSE_EMPTY_REJECTED still emits full kept universe (not empty)."""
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
        await app._maybe_refresh_universe(
            rest, stream, "c1", datetime(2026, 11, 16, 8, 45, tzinfo=HCM)
        )
    finally:
        monkey.undo()
        app.writer.flush()
        app.writer.close()

    events = _conn_events(Path(app.settings.bronze_dir))
    full = [e for e in events if e["event"] == "universe"]
    assert full
    assert full[0]["detail"]["equities"] == ["HPG", "SSI"]
    assert "41I1GB000" in full[0]["detail"]["futures"]
