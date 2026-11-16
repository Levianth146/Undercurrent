"""FORMULAS N/A — F001 minimal Avro peek: raw tag byte + key field only.

Tag is the RAW first byte (configs/neo_type_ids.yaml) — never zigzag-decode it.
Full field decoding is F002 (configs/neo_avro_schema.yaml).
"""

from __future__ import annotations

from dataclasses import dataclass

# Raw tags (must match configs/neo_type_ids.yaml)
STOCK_INFO = 0x03
MARKET_INFO = 0x02
INDEX_MINUTE = 0x0A
MARKET_SESSION = 0x1A

# marketInfo fields 0..10 wire types (docs/NEO_FIELDS.md §2.0) — skip only, no decode.
_MARKET_INFO_SKIP: tuple[dict[int, str], ...] = (
    {1: "str"},  # dateString
    {1: "str"},  # indexValue
    {1: "str"},  # indexTime
    {1: "f32"},  # indexChange
    {1: "f32"},  # indexPercentChange
    {1: "long"},  # cum volume
    {1: "long"},  # cum value
    {1: "str"},  # marketStatus
    {1: "long"},  # breadth
    {1: "long"},
    {1: "long"},
)


@dataclass(frozen=True)
class PeekResult:
    type_id: int | None
    key: str | None
    error: str | None = None


def _read_zigzag(buf: bytes, i: int) -> tuple[int, int]:
    """Zigzag varint for field values / string lengths — never for the tag byte."""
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


def _skip_union(buf: bytes, i: int, branches: dict[int, str]) -> int:
    branch, i = _read_zigzag(buf, i)
    if branch == 0:
        return i
    typ = branches.get(branch)
    if typ is None:
        raise ValueError(f"unexpected_union_branch={branch}")
    if typ == "str":
        length, i = _read_zigzag(buf, i)
        if length < 0 or i + length > len(buf):
            raise ValueError("bad_string_length")
        return i + length
    if typ == "f32":
        return i + 4
    if typ == "f64":
        return i + 8
    if typ == "long":
        _, i = _read_zigzag(buf, i)
        return i
    raise ValueError(f"unknown_wire_type={typ}")


def _read_union_string(buf: bytes, i: int) -> tuple[str | None, int]:
    """First union field that is null|string (branch 0 null, branch 1 str)."""
    branch, i = _read_zigzag(buf, i)
    if branch == 0:
        return None, i
    if branch != 1:
        raise ValueError(f"unexpected_union_branch={branch}")
    key, i = _read_avro_string(buf, i)
    return key, i


def peek_frame(payload: bytes) -> PeekResult:
    """Peek tag + key only. stockInfo: plain string; others: first union string key."""
    if not payload:
        return PeekResult(None, None, "empty")
    try:
        type_id = payload[0]
        if len(payload) < 2:
            return PeekResult(type_id, None, "no_fields")
        if type_id == STOCK_INFO:
            # head: plain Avro string (no union) — neo_avro_schema.yaml
            key, _ = _read_avro_string(payload, 1)
            return PeekResult(type_id, key, None)
        if type_id == MARKET_SESSION or type_id == INDEX_MINUTE:
            # field 0 = marketCode / indexCode (union string)
            ukey, _ = _read_union_string(payload, 1)
            return PeekResult(type_id, ukey, None)
        if type_id == MARKET_INFO:
            # field 11 = indexCode; skip 0..10 without decoding values
            i = 1
            for branches in _MARKET_INFO_SKIP:
                i = _skip_union(payload, i, branches)
            ukey, _ = _read_union_string(payload, i)
            return PeekResult(type_id, ukey, None)
        # Unknown tag: keep raw; no key peek
        return PeekResult(type_id, None, None)
    except Exception as exc:  # noqa: BLE001 — peek must never drop frames
        tid: int | None = payload[0] if payload else None
        return PeekResult(tid, None, str(exc))


def encode_test_frame(type_id: int, key: str | None) -> bytes:
    """Helper for unit tests: raw tag + minimal layout for the key field."""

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
            parts.append(zz(0))
        else:
            raw = key.encode("utf-8")
            parts.append(zz(len(raw)))
            parts.append(raw)
        return b"".join(parts)
    if type_id == MARKET_INFO:
        # null-skip fields 0..10 then union string at 11
        for _ in range(11):
            parts.append(zz(0))
        if key is None:
            parts.append(zz(0))
        else:
            raw = key.encode("utf-8")
            parts.append(zz(1))
            parts.append(zz(len(raw)))
            parts.append(raw)
        return b"".join(parts)
    # marketSession / indexMinute / default: first union string
    if key is None:
        parts.append(zz(0))
    else:
        raw = key.encode("utf-8")
        parts.append(zz(1))
        parts.append(zz(len(raw)))
        parts.append(raw)
    return b"".join(parts)
