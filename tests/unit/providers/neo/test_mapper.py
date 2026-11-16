from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from pathlib import Path

from undercurrent.providers.neo.decode import DecodeSuccess, decode_frame
from undercurrent.providers.neo.mapper import (
    is_futures_symbol,
    map_stock_info_foreign,
    map_stock_info_quote,
)


def test_map_equity_quote_from_fixture() -> None:
    line = next(
        json.loads(x)
        for x in Path("tests/fixtures/neo/ws_frames_2026-11-16.jsonl").read_text().splitlines()
        if x.strip() and json.loads(x).get("kind") == "equity"
    )
    raw = base64.b64decode(line["payload_b64"])
    dec = decode_frame(raw)
    assert isinstance(dec, DecodeSuccess)
    ts = datetime(2026, 11, 16, 2, 15, tzinfo=UTC)
    q, _events = map_stock_info_quote(
        dec.fields, recv_ts=ts, raw=raw, bronze_ref="f:1", phase="ATO", exchange="HOSE"
    )
    assert q.ts_source == "RECV"
    assert q.symbol == line["expected_key"]
    assert q.exchange_ts == ts
    f = map_stock_info_foreign(dec.fields, recv_ts=ts, raw=raw, bronze_ref="f:1")
    assert f.cum_buy_vol is None or isinstance(f.cum_buy_vol, int)


def test_futures_symbol() -> None:
    assert is_futures_symbol("41I1GB000")
    assert not is_futures_symbol("FPT")
