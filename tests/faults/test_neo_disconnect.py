"""Disconnect → GAP + rest_snapshot meta (unit-level orchestration)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from undercurrent.collector.bronze_writer import BronzeWriter, read_bronze_file
from undercurrent.collector.dq_sink import DqSink
from undercurrent.collector.main import write_reconnect_snapshot
from undercurrent.collector.universe import FutureContract, WatchedUniverse


@pytest.mark.asyncio
async def test_reconnect_snapshot_and_gap(tmp_path: Path) -> None:
    writer = BronzeWriter(tmp_path)
    dq = DqSink()
    universe = WatchedUniverse(
        equities=["HPG", "VPB"],
        futures=[FutureContract(code="41I1GB000", last_trading_date=date(2026, 11, 19))],
    )
    rest = MagicMock()
    rest.stock_detail = AsyncMock(return_value={"status": 1, "data": {"content": []}})
    rest.fu_stock_detail = AsyncMock(return_value={"status": 1, "data": {"content": []}})

    await write_reconnect_snapshot(
        rest,
        writer,
        universe,
        conn_id="c-reconnect",
        disconnect_interval_ms=30_000,
        dq=dq,
    )
    writer.close()

    assert any(i.code == "GAP" for i in dq.issues)
    gap = next(i for i in dq.issues if i.code == "GAP")
    assert gap.detail["disconnect_interval_ms"] == 30_000

    files = list(tmp_path.rglob("rest_snapshot-*.jsonl.zst"))  # noqa: ASYNC240
    assert files
    rows = read_bronze_file(files[0])
    assert rows[0]["meta"]["reason"] == "reconnect"
    assert rows[0]["meta"]["disconnect_interval_ms"] == 30_000
    rest.stock_detail.assert_awaited_once()
    rest.fu_stock_detail.assert_awaited_once()
