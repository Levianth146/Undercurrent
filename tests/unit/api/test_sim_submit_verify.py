"""Pretrade hash input verification."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from undercurrent.api.deps import verify_pretrade_inputs


def test_match_ok() -> None:
    snap = {
        "inputs_echo": {
            "symbol": "VIC",
            "side": "BUY",
            "as_of": "2026-11-16T13:04:03+07:00",
            "notional": "10000000000",
        }
    }
    verify_pretrade_inputs(
        snap,
        symbol="VIC",
        side="BUY",
        as_of="2026-11-16T13:04:03+07:00",
        portfolio=None,
        notional="10000000000",
        qty=None,
    )


def test_mismatch_symbol() -> None:
    snap = {"inputs_echo": {"symbol": "VIC", "side": "BUY", "as_of": "2026-11-16T13:04:03"}}
    with pytest.raises(HTTPException) as ei:
        verify_pretrade_inputs(
            snap,
            symbol="HPG",
            side="BUY",
            as_of="2026-11-16T13:04:03",
            portfolio=None,
            notional=None,
            qty=100,
        )
    assert ei.value.status_code == 422
