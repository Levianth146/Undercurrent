"""Submitted WORKING order → sim advance → persist FILLED/PARTIAL_EOD + fills + TCA."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from tests.integration.conftest import database_name

from undercurrent.engine.main import persist_sim_results
from undercurrent.engine.sim_execution_module import SimExecutionModule
from undercurrent.execution.simulator import (
    IntervalContext,
    SimOrderState,
    advance_order_on_interval,
    end_session,
    snap_from_levels,
)
from undercurrent.execution.tca import build_tca, tca_to_dict
from undercurrent.risk.portfolio import SimPortfolioProvider
from undercurrent.store import repositories as repos

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


@pytest.mark.usefixtures("test_database")
def test_persist_sim_uses_numeric_portfolio_and_survives_bad_snap(
    db_engine: Engine, test_database: str
) -> None:
    assert database_name(test_database).startswith("undercurrent_test")
    assert database_name(test_database) != "undercurrent"
    eng = db_engine

    path = Path("configs/portfolio_init.yaml")
    if not path.is_file():
        pytest.skip("portfolio_init.yaml missing")

    with eng.begin() as conn:
        pid, code = repos.ensure_sim_portfolio(conn, path)
        assert code == "sim_default"
        repos.ensure_instrument(conn, "VIC", "HOSE", "EQUITY")

        # Insert a WORKING user order (lot-sized)
        decision = datetime(2026, 11, 16, 13, 4, 3, 386000, tzinfo=HCM)
        oid = repos.insert_sim_order(
            conn,
            {
                "portfolio_id": pid,
                "symbol": "VIC",
                "side": "BUY",
                "qty": 200,
                "limit_px": None,
                "participation": 0.10,
                "decision_ts": decision,
                "arrival_ts": decision,
                "status": "WORKING",
                "pretrade": json.dumps({"overall": "WARN", "impact_bps": [16.0, 30.0]}),
                "tca": None,
                "run_id": "TEST-SIM-PERSIST",
                "research_mode": False,
                "gate_overall": "WARN",
                "reserve_cash_vnd": Decimal("50000000"),
                "reserve_qty": None,
            },
        )

    # Advance in-memory (hand interval with fill + phantom-safe book)
    order = SimOrderState(
        order_id=oid,
        symbol="VIC",
        side="BUY",
        qty=200,
        limit_px=None,
        rho=1.0,
        arrival_ts=decision,
        status="WORKING",
        research_mode=False,
        gate_overall="WARN",
        ceil_px=Decimal("300000"),
        reserve_cash_vnd=Decimal("50000000"),
        reserve_initial_cash=Decimal("50000000"),
    )
    snap0 = snap_from_levels(
        bid=[(247900.0, 100)],
        ask=[(248100.0, 500), (248200.0, 400)],
    )
    snap1 = snap_from_levels(
        bid=[(247900.0, 100)],
        ask=[(248100.0, 300), (248200.0, 400)],
    )
    ctx = IntervalContext(
        t0=decision,
        t1=datetime(2026, 11, 16, 13, 5, 0, tzinfo=HCM),
        delta_v=5000,
        phase="CONT_PM",
        snap0=snap0,
        snap1=snap1,
        exec_at_price={Decimal("248100"): 200},
    )
    advance_order_on_interval(order, ctx, fee_rate=0.0015)
    if order.status == "WORKING":
        end_session(order)
    assert order.status in {"FILLED", "PARTIAL_EOD"}
    assert order.filled_qty > 0

    mid = Decimal("248000")
    tca = build_tca(
        side="BUY",
        qty=order.qty,
        fills=order.fills,
        p_dec=mid,
        p_arr=mid,
        p_end=mid,
        status="FILLED" if order.status == "FILLED" else "PARTIAL_EOD",
        phantom_refused_qty=order.phantom_refused_qty,
        phantom_refused_vnd=order.phantom_refused_vnd,
        forecast_impact_bps=(16.0, 30.0),
    )

    port = SimPortfolioProvider(path)
    port.load()
    sim = SimExecutionModule(portfolio=port, portfolio_id=pid)
    sim.register(order)
    # sync fill log from advance
    for sl in order.fills:
        sim.fills_log.append((oid, sl))
    sim.tca_by_order[oid] = tca_to_dict(tca)
    # valid minute mark
    sim.snapshots.append(port.mark(decision, {"VIC": mid}, portfolio_id=pid))
    # poisoned snap must be skipped (string id) and must NOT abort txn
    sim.snapshots.append(
        {
            "ts": decision,
            "portfolio_id": "sim",
            "nav": 0,
            "hhi": 0.0,
            "top1": 0.0,
            "top3": 0.0,
            "max_liq_days": None,
            "details": "{}",
        }
    )

    with eng.begin() as conn:
        persist_sim_results(conn, sim, config_hash_s="test_cfg_sim_persist")

    with eng.connect() as conn:
        row = repos.load_sim_order(conn, oid)
        assert row is not None
        assert row["status"] in {"FILLED", "PARTIAL_EOD"}
        assert row["tca"] is not None
        tca_db = row["tca"] if isinstance(row["tca"], dict) else json.loads(row["tca"])
        assert tca_db.get("tca_hash")
        assert "IS_bps" in tca_db
        fills = repos.load_sim_fills(conn, oid, config_hash="test_cfg_sim_persist")
        assert len(fills) >= 1
        assert all(f["order_id"] == oid for f in fills)
        # numeric portfolio snapshot present
        n_snap = conn.execute(
            text("SELECT count(*) FROM risk.portfolio_snapshot WHERE portfolio_id = :p"),
            {"p": pid},
        ).scalar()
        assert int(n_snap or 0) >= 1
