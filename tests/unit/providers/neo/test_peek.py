from __future__ import annotations

import base64
import json
from pathlib import Path

from undercurrent.collector.main import load_type_id_map, topic_for_peek
from undercurrent.providers.neo.peek import (
    MARKET_INFO,
    MARKET_SESSION,
    STOCK_INFO,
    encode_test_frame,
    peek_frame,
)

WS_FRAMES = Path("tests/fixtures/neo/ws_frames_2026-11-16.jsonl")


def _load_frames() -> list[dict]:
    rows: list[dict] = []
    for line in WS_FRAMES.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def test_peek_stock_info_synthetic() -> None:
    raw = encode_test_frame(STOCK_INFO, "HPG")
    r = peek_frame(raw)
    assert r.type_id == STOCK_INFO
    assert r.key == "HPG"
    assert r.error is None


def test_peek_market_session_synthetic() -> None:
    raw = encode_test_frame(MARKET_SESSION, "HOSE")
    r = peek_frame(raw)
    assert r.type_id == MARKET_SESSION
    assert r.key == "HOSE"


def test_peek_market_info_field11_synthetic() -> None:
    raw = encode_test_frame(MARKET_INFO, "VN30")
    r = peek_frame(raw)
    assert r.type_id == MARKET_INFO
    assert r.key == "VN30"


def test_peek_null_key() -> None:
    raw = encode_test_frame(MARKET_SESSION, None)
    r = peek_frame(raw)
    assert r.type_id == MARKET_SESSION
    assert r.key is None


def test_peek_empty() -> None:
    r = peek_frame(b"")
    assert r.type_id is None


def test_peek_all_fixture_frames_no_peek_fail() -> None:
    type_ids = load_type_id_map("configs/neo_type_ids.yaml")
    frames = _load_frames()
    assert len(frames) >= 15
    for row in frames:
        raw = base64.b64decode(row["payload_b64"])
        tag = int(row["tag"], 16)
        assert raw[0] == tag
        r = peek_frame(raw)
        assert r.error is None, (row["topic"], r.error)
        assert r.type_id == tag
        assert r.key == row["expected_key"]
        topic = topic_for_peek(r.type_id, r.key, type_ids, None)
        assert topic == row["topic"]


def test_fixture_kinds_present() -> None:
    frames = _load_frames()
    kinds = {(f["topic"], f["kind"]) for f in frames}
    assert ("stockInfo", "equity") in kinds
    assert ("stockInfo", "futures") in kinds
    assert ("marketInfo", "index") in kinds
    assert ("indexMinute", "index") in kinds
    assert ("marketSession", "session") in kinds
