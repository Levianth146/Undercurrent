"""Idempotent sim submit (409) + cancel WORKING with no fills."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from undercurrent.api.routers import sim_orders as so
from undercurrent.store import repositories as repos


def test_find_sim_order_by_pretrade_hash_sql_shape() -> None:
    conn = MagicMock()
    conn.execute.return_value.mappings.return_value.first.return_value = {
        "order_id": 43,
        "status": "WORKING",
        "portfolio_id": 1,
    }
    row = repos.find_sim_order_by_pretrade_hash(
        conn, result_hash="abc", portfolio_id=1
    )
    assert row is not None
    assert row["order_id"] == 43
    sql = str(conn.execute.call_args[0][0])
    assert "result_hash" in sql
    assert "portfolio_id" in sql


def test_cancel_working_releases_reserve() -> None:
    conn = MagicMock()
    # FOR UPDATE select
    working = {
        "order_id": 44,
        "status": "WORKING",
        "reserve_cash_vnd": Decimal("100"),
        "reserve_qty": 0,
        "decision_ts": None,
    }
    cancelled = {**working, "status": "CANCELLED", "reserve_cash_vnd": 0, "reserve_qty": 0}
    conn.execute.return_value.mappings.return_value.first.side_effect = [
        working,
        cancelled,
    ]
    conn.execute.return_value.scalar.return_value = 0  # fills count

    with patch.object(repos, "update_sim_order") as upd:
        out = repos.cancel_working_sim_order(conn, order_id=44)
    assert out["status"] == "CANCELLED"
    kwargs = upd.call_args[0][2]
    assert kwargs["status"] == "CANCELLED"
    assert kwargs["reserve_cash_vnd"] == 0


def test_cancel_rejects_filled() -> None:
    conn = MagicMock()
    conn.execute.return_value.mappings.return_value.first.return_value = {
        "order_id": 42,
        "status": "WORKING",
    }
    conn.execute.return_value.scalar.return_value = 3
    with pytest.raises(ValueError, match="has_fills"):
        repos.cancel_working_sim_order(conn, order_id=42)


def test_post_sim_order_duplicate_returns_409() -> None:
    body = so.SimOrderBody(
        symbol="VIC",
        side="BUY",
        as_of="2026-11-19T13:30:00+07:00",
        pretrade_result_hash="hash-dup",
        notional="10000000000",
        portfolio="sim_default",
    )
    conn = MagicMock()
    snap = {
        "result_hash": "hash-dup",
        "config_hash": "cfg",
        "Q": 41400,
        "overall": "PASS",
        "impact_bps": [16.0, 30.0],
        "cost_vnd": [0, 0],
        "checks": [],
        "inputs_echo": {},
        "data_as_of": "2026-11-19T13:30:00+07:00",
    }
    with (
        patch.object(so, "load_pretrade_snapshot", return_value=snap),
        patch.object(so, "active_pretrade_config_hash", return_value="cfg"),
        patch.object(so, "verify_pretrade_inputs"),
        patch.object(so, "mid_from_snapshot", return_value=Decimal("242000")),
        patch.object(so, "active_engine_config_hash", return_value="eng"),
        patch.object(so, "_parse_as_of", return_value=so._parse_as_of("2026-11-19T13:30:00+07:00")),
        patch.object(so, "default_paths", return_value=("l", "f", "p")),
        patch.object(so, "load_limits", return_value=MagicMock(participation_rate=0.1)),
        patch.object(so, "load_fees", return_value=MagicMock()),
        patch.object(
            repos,
            "find_sim_order_by_pretrade_hash",
            return_value={"order_id": 43, "status": "WORKING"},
        ),
    ):
        conn.execute.return_value.mappings.return_value.first.return_value = {
            "portfolio_id": 1
        }
        with pytest.raises(HTTPException) as ei:
            so.post_sim_order(body, conn)
        assert ei.value.status_code == 409
        assert ei.value.detail["order_id"] == 43
        assert ei.value.detail["error"] == "DUPLICATE_PRETRADE"
