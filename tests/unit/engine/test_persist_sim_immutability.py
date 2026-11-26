"""persist_sim_results: identical → no write; drift → raise before any write; bump → write."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from undercurrent.engine.main import persist_sim_results
from undercurrent.engine.sim_execution_module import SimExecutionModule
from undercurrent.execution.sim_immutability import (
    SimResultDrift,
    SimResultView,
    canon_fills,
    result_key,
)
from undercurrent.execution.simulator import FillSlice, SimOrderState

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
T = datetime(2026, 11, 16, 13, 4, 38, tzinfo=HCM)
CFG = "cfg1"


def _sim(*, px: Decimal = Decimal("248100"), tca_hash: str = "h1") -> SimExecutionModule:
    sim = SimExecutionModule(portfolio_id=1)
    sl = FillSlice(ts=T, px=px, qty=200, fee_vnd=Decimal("74.43"))
    sim.register(
        SimOrderState(
            order_id=42,
            symbol="VIC",
            side="BUY",
            qty=200,
            limit_px=None,
            rho=0.1,
            arrival_ts=T,
            decision_ts=T,
            status="FILLED",
            research_mode=False,
            fills=[sl],
            filled_qty=200,
            reserve_cash_vnd=Decimal(0),
            reserve_qty=0,
        )
    )
    sim.fills_log.append((42, sl))
    sim.tca_by_order[42] = {"tca_hash": tca_hash, "status": "FILLED"}
    return sim


def _key(sim_logic: str = "sim-execution-v2") -> dict[str, str]:
    return result_key(
        sim_logic=sim_logic, config_hash=CFG, pretrade_result_hash="pre1", bronze_neo_fp="b1"
    )


def _stored(meta: dict[str, str] | None) -> SimResultView:
    return SimResultView(
        status="FILLED",
        tca_hash="h1",
        fills=canon_fills([(T, Decimal("248100.00"), 200, Decimal("74.43"))]),
        meta=meta,
    )


def _run(sim: SimExecutionModule, stored: SimResultView, key: dict[str, str]) -> dict[str, Any]:
    calls: dict[str, Any] = {}
    with (
        patch(
            "undercurrent.execution.sim_immutability.load_stored_result",
            return_value=(stored, "pre1"),
        ),
        patch(
            "undercurrent.execution.replay_semantics.replace_sim_fills_for_config",
            side_effect=lambda *a, **k: calls.setdefault("fills", []).append(k),
        ),
        patch(
            "undercurrent.store.repositories.update_sim_order",
            side_effect=lambda _c, oid, fields: calls.setdefault("order", []).append(
                (oid, fields)
            ),
        ),
    ):
        persist_sim_results(MagicMock(), sim, config_hash_s=CFG, result_key=key)
    return calls


def test_identical_rerun_writes_nothing_for_order() -> None:
    calls = _run(_sim(), _stored(_key()), _key())
    assert "fills" not in calls
    assert "order" not in calls


def test_drift_raises_before_any_write() -> None:
    with pytest.raises(SimResultDrift) as ei:
        _run(_sim(px=Decimal("248200"), tca_hash="h2"), _stored(_key()), _key())
    assert ei.value.details[0]["order_id"] == 42
    assert "LOGIC_DRIFT" in ei.value.details[0]["reason"]


def test_bumped_logic_rewrites_and_stamps_meta() -> None:
    old = _key("sim-execution-v1")
    calls = _run(_sim(px=Decimal("248200"), tca_hash="h2"), _stored(old), _key())
    assert calls["fills"] and calls["order"]
    oid, fields = calls["order"][0]
    import json

    tca = json.loads(fields["tca"])
    assert oid == 42
    assert tca["tca_hash"] == "h2"
    assert tca["meta"] == _key()
