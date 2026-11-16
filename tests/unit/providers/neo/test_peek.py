from __future__ import annotations

import base64
from pathlib import Path

from undercurrent.providers.neo.peek import (
    INDEX_TICK,
    MARKET_INFO,
    MARKET_SESSION,
    STOCK_INFO,
    encode_test_frame,
    peek_frame,
)

FRAMES = Path("tests/fixtures/neo/frames")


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


def test_peek_null_key() -> None:
    raw = encode_test_frame(MARKET_SESSION, None)
    r = peek_frame(raw)
    assert r.type_id == MARKET_SESSION
    assert r.key is None


def test_peek_failure_keeps_going() -> None:
    r = peek_frame(b"\xff")
    assert r.type_id == 0xFF
    assert r.key is None


def test_peek_empty() -> None:
    r = peek_frame(b"")
    assert r.type_id is None


def test_peek_real_stockinfo_fixtures() -> None:
    expected = {"ACB", "HPG", "MBB"}
    found: set[str] = set()
    for name in ("stockInfo_01.b64", "stockInfo_02.b64", "stockInfo_03.b64"):
        raw = base64.b64decode((FRAMES / name).read_text().strip())
        assert raw[0] == STOCK_INFO
        r = peek_frame(raw)
        assert r.error is None
        assert r.type_id == STOCK_INFO
        assert r.key in expected
        found.add(r.key or "")
    assert found == expected


def test_peek_real_marketinfo_fixtures() -> None:
    for name in ("marketInfo_01.b64", "marketInfo_02.b64", "marketInfo_03.b64"):
        raw = base64.b64decode((FRAMES / name).read_text().strip())
        assert raw[0] == MARKET_INFO
        r = peek_frame(raw)
        assert r.type_id == MARKET_INFO
        assert r.error is None


def test_peek_real_indextick_fixtures() -> None:
    for name in ("indexTick_01.b64", "indexTick_02.b64", "indexTick_03.b64"):
        raw = base64.b64decode((FRAMES / name).read_text().strip())
        assert raw[0] == INDEX_TICK
        r = peek_frame(raw)
        assert r.type_id == INDEX_TICK
        assert r.key  # VNINDEX etc.


def test_peek_real_marketsession_fixtures() -> None:
    for name in ("marketSession_01.b64", "marketSession_02.b64", "marketSession_03.b64"):
        raw = base64.b64decode((FRAMES / name).read_text().strip())
        assert raw[0] == MARKET_SESSION
        r = peek_frame(raw)
        assert r.type_id == MARKET_SESSION
        assert r.key in {"HOSE", "HNX", "FU", "UPCOM"}
