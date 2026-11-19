"""Pretrade hash load + strict verify + mid (F008 review)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from undercurrent.api.deps import (
    load_pretrade_snapshot,
    mid_from_snapshot,
    verify_pretrade_inputs,
)


def _snap(**echo: Any) -> dict[str, Any]:
    base = {
        "symbol": "VIC",
        "side": "BUY",
        "as_of": "2026-11-16T13:04:03+07:00",
        "portfolio": "sim_default",
        "notional_vnd": "10000000000",
        "quantity": None,
        "config_hash": "pch_active",
        "mid": "45250",
    }
    base.update(echo)
    return {"inputs_echo": base, "config_hash": "pch_active", "mid": base.get("mid")}


def test_verify_match_ok() -> None:
    verify_pretrade_inputs(
        _snap(),
        symbol="VIC",
        side="BUY",
        as_of="2026-11-16T13:04:03+07:00",
        portfolio="sim_default",
        notional="10000000000",
        qty=None,
        active_pretrade_hash="pch_active",
    )


def test_verify_missing_field_is_mismatch() -> None:
    snap = _snap()
    del snap["inputs_echo"]["portfolio"]
    with pytest.raises(HTTPException) as ei:
        verify_pretrade_inputs(
            snap,
            symbol="VIC",
            side="BUY",
            as_of="2026-11-16T13:04:03+07:00",
            portfolio="sim_default",
            notional="10000000000",
            qty=None,
            active_pretrade_hash="pch_active",
        )
    assert ei.value.status_code == 422
    assert ei.value.detail["error"] == "PRETRADE_INPUT_MISMATCH"
    assert "portfolio" in ei.value.detail["fields"]


def test_verify_symbol_mismatch() -> None:
    with pytest.raises(HTTPException) as ei:
        verify_pretrade_inputs(
            _snap(),
            symbol="HPG",
            side="BUY",
            as_of="2026-11-16T13:04:03+07:00",
            portfolio="sim_default",
            notional="10000000000",
            qty=None,
            active_pretrade_hash="pch_active",
        )
    assert ei.value.detail["error"] == "PRETRADE_INPUT_MISMATCH"


def test_verify_config_changed() -> None:
    with pytest.raises(HTTPException) as ei:
        verify_pretrade_inputs(
            _snap(),
            symbol="VIC",
            side="BUY",
            as_of="2026-11-16T13:04:03+07:00",
            portfolio="sim_default",
            notional="10000000000",
            qty=None,
            active_pretrade_hash="pch_newer",
        )
    assert ei.value.status_code == 422
    assert ei.value.detail["error"] == "PRETRADE_CONFIG_CHANGED"


def test_mid_required() -> None:
    snap = {"inputs_echo": {"symbol": "VIC"}, "config_hash": "x"}
    with pytest.raises(HTTPException) as ei:
        mid_from_snapshot(snap)
    assert ei.value.detail["error"] == "MID_REQUIRED"


def test_mid_from_echo() -> None:
    assert mid_from_snapshot(_snap()) == Decimal("45250")


def test_load_pretrade_exact_hash_only() -> None:
    conn = MagicMock()
    result = MagicMock()
    result.mappings.return_value.first.return_value = None
    conn.execute.return_value = result
    assert load_pretrade_snapshot(conn, result_hash="abc123fullhash") is None
    sql = str(conn.execute.call_args[0][0]).upper()
    assert "LIKE" not in sql
    assert ":FULL" in sql
    params = conn.execute.call_args[0][1]
    assert params["full"] == "abc123fullhash"
    assert list(params.keys()) == ["full"]
