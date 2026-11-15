"""FORMULAS N/A — F001 minimal Avro peek: zigzag type_id + first union string.

Full field decoding is F002.
"""

from __future__ import annotations

from dataclasses import dataclass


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
            # zigzag decode
            n = (result >> 1) ^ -(result & 1)
            return n, i
        shift += 7
        if shift > 70:
            raise ValueError("zigzag too long")
    raise ValueError("truncated zigzag")


def peek_frame(payload: bytes) -> PeekResult:
    """Read type_id then first union-wrapped string; never raises for bad input."""
    if not payload:
        return PeekResult(None, None, "empty")
    try:
        type_id, i = _read_zigzag(payload, 0)
        if i >= len(payload):
            return PeekResult(type_id, None, "no_fields")
        branch, i = _read_zigzag(payload, i)
        if branch == 0:
            return PeekResult(type_id, None, None)  # null
        if branch != 1:
            return PeekResult(type_id, None, f"unexpected_union_branch={branch}")
        length, i = _read_zigzag(payload, i)
        if length < 0 or i + length > len(payload):
            return PeekResult(type_id, None, "bad_string_length")
        key = payload[i : i + length].decode("utf-8")
        return PeekResult(type_id, key, None)
    except Exception as exc:  # noqa: BLE001 — peek must never drop frames
        return PeekResult(None, None, str(exc))


def encode_test_frame(type_id: int, key: str | None) -> bytes:
    """Helper for unit tests: encode type_id + optional first string field."""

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

    parts = [zz(type_id)]
    if key is None:
        parts.append(zz(0))
    else:
        raw = key.encode("utf-8")
        parts.append(zz(1))
        parts.append(zz(len(raw)))
        parts.append(raw)
    return b"".join(parts)
