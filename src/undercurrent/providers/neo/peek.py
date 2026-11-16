"""FORMULAS N/A — F001 minimal Avro peek: raw type byte + first string.

Type id is the RAW first byte of the frame (not zigzag). Full field decoding is F002.
"""

from __future__ import annotations

from dataclasses import dataclass

# Known raw type bytes (configs/neo_type_ids.yaml)
STOCK_INFO = 0x03
MARKET_INFO = 0x02
INDEX_TICK = 0x0A
MARKET_SESSION = 0x1A


@dataclass(frozen=True)
class PeekResult:
    type_id: int | None
    key: str | None
    error: str | None = None


def _read_zigzag(buf: bytes, i: int) -> tuple[int, int]:
    shift = 0
    result = 0
    while i < len(buf):
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            n = (result >> 1) ^ -(result & 1)
            return n, i
        shift += 7
        if shift > 70:
            raise ValueError("zigzag too long")
    raise ValueError("truncated zigzag")


def _read_avro_string(buf: bytes, i: int) -> tuple[str, int]:
    length, i = _read_zigzag(buf, i)
    if length < 0 or i + length > len(buf):
        raise ValueError("bad_string_length")
    return buf[i : i + length].decode("utf-8"), i + length


def peek_frame(payload: bytes) -> PeekResult:
    """Read raw type byte; for stockInfo peek symbol as Avro string after byte 0."""
    if not payload:
        return PeekResult(None, None, "empty")
    try:
        type_id = payload[0]
        if len(payload) < 2:
            return PeekResult(type_id, None, "no_fields")
        if type_id == STOCK_INFO:
            # stockInfo: symbol = Avro string immediately after the type byte
            key, _ = _read_avro_string(payload, 1)
            return PeekResult(type_id, key, None)
        # Other channels: type byte + optional union(null|string) + string
        branch, i = _read_zigzag(payload, 1)
        if branch == 0:
            return PeekResult(type_id, None, None)
        if branch != 1:
            return PeekResult(type_id, None, f"unexpected_union_branch={branch}")
        key, _ = _read_avro_string(payload, i)
        return PeekResult(type_id, key, None)
    except Exception as exc:  # noqa: BLE001 — peek must never drop frames
        tid: int | None = payload[0] if payload else None
        return PeekResult(tid, None, str(exc))


def encode_test_frame(type_id: int, key: str | None) -> bytes:
    """Helper for unit tests: raw type byte + channel layout."""

    def zz(n: int) -> bytes:
        n = (n << 1) ^ (n >> 63)
        out = bytearray()
        while True:
            b = n & 0x7F
            n >>= 7
            if n:
                out.append(b | 0x80)
            else:
                out.append(b)
                return bytes(out)

    parts = [bytes([type_id & 0xFF])]
    if type_id == STOCK_INFO:
        if key is None:
            parts.append(zz(0))  # empty string length 0
        else:
            raw = key.encode("utf-8")
            parts.append(zz(len(raw)))
            parts.append(raw)
        return b"".join(parts)
    if key is None:
        parts.append(zz(0))  # null union branch
    else:
        raw = key.encode("utf-8")
        parts.append(zz(1))
        parts.append(zz(len(raw)))
        parts.append(raw)
    return b"".join(parts)
