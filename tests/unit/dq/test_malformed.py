from __future__ import annotations

from undercurrent.providers.neo.decode import DecodeFailure, decode_frame


def test_unlisted_branch_decode_failure() -> None:
    payload = bytes([0x03, 0x00, 0xC6, 0x01])
    r = decode_frame(payload)
    assert isinstance(r, DecodeFailure)
    assert r.error == "unlisted_branch"
