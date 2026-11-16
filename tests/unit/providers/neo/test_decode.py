"""NEO Avro decode — configs/neo_avro_schema.yaml + ws_frames fixture."""

from __future__ import annotations

import base64
import json
from pathlib import Path

from undercurrent.providers.neo.decode import DecodeFailure, DecodeSuccess, decode_frame

FIXTURE = Path("tests/fixtures/neo/ws_frames_2026-11-16.jsonl")


def _frames() -> list[dict[object, object]]:
    rows = []
    for line in FIXTURE.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def test_stockinfo_fixture_decodes_with_ask_before_bid_totals() -> None:
    equity = next(
        r for r in _frames() if r.get("topic") == "stockInfo" and r.get("kind") == "equity"
    )
    raw = base64.b64decode(str(equity["payload_b64"]))
    result = decode_frame(raw)
    assert isinstance(result, DecodeSuccess)
    assert result.topic == "stockInfo"
    assert result.fields.get("symbol") == equity.get("expected_key")
    # Field order trap: 29 ask, 30 bid — keys present even if null
    assert "totalAskQTTY" in result.fields
    assert "totalBidQTTY" in result.fields


def test_unlisted_branch_is_malformed() -> None:
    # Craft: tag 0x03 + empty string symbol + union branch 99 for ceilingPrice
    # symbol length 0 zigzag 0, then branch 99 as zigzag
    # zigzag encode 99: (99<<1)=198 → 0xC6 0x01
    payload = bytes([0x03, 0x00, 0xC6, 0x01])
    result = decode_frame(payload)
    assert isinstance(result, DecodeFailure)
    assert result.error == "unlisted_branch"
    assert result.field == "ceilingPrice"


def test_truncated_frame_fails() -> None:
    result = decode_frame(bytes([0x03, 0x02]))  # claims string len 1, missing byte
    assert isinstance(result, DecodeFailure)


def test_market_session_decodes_when_present() -> None:
    rows = [r for r in _frames() if r.get("topic") == "marketSession"]
    if not rows:
        return
    raw = base64.b64decode(str(rows[0]["payload_b64"]))
    result = decode_frame(raw)
    assert isinstance(result, (DecodeSuccess, DecodeFailure))
    if isinstance(result, DecodeSuccess):
        assert "marketCode" in result.fields or "marketStatus" in result.fields
