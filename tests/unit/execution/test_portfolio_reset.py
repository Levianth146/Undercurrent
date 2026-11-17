"""portfolio_reset — delete NON-research sim state; re-seed from YAML."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from undercurrent.execution.portfolio_reset import main as reset_main
from undercurrent.store import repositories as repos
from undercurrent.store.db import make_engine

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_portfolio_reset_refuses_without_yes_and_applies_with_yes() -> None:
    try:
        eng = make_engine()
        with eng.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"db unavailable: {exc}")

    path = Path("configs/portfolio_init.yaml")
    if not path.is_file():
        pytest.skip("portfolio_init.yaml missing")

    with eng.begin() as conn:
        pid, code = repos.ensure_sim_portfolio(conn, path)
        repos.ensure_instrument(conn, "VIC", "HOSE", "EQUITY")
        ts = datetime(2026, 11, 16, 13, 4, tzinfo=HCM)
        user_oid = repos.insert_sim_order(
            conn,
            {
                "portfolio_id": pid,
                "symbol": "VIC",
                "side": "BUY",
                "qty": 200,
                "limit_px": None,
                "participation": 0.1,
                "decision_ts": ts,
                "arrival_ts": ts,
                "status": "FILLED",
                "pretrade": json.dumps({"overall": "PASS"}),
                "tca": None,
                "run_id": "TEST-RESET-USER",
                "research_mode": False,
                "gate_overall": "PASS",
                "reserve_cash_vnd": Decimal("0"),
                "reserve_qty": None,
            },
        )
        repos.insert_sim_fill(
            conn,
            {
                "order_id": user_oid,
                "ts": ts,
                "px": Decimal("248100"),
                "qty": 200,
                "fee_vnd": Decimal("100"),
            },
        )
        research_oid = repos.insert_sim_order(
            conn,
            {
                "portfolio_id": pid,
                "symbol": "VIC",
                "side": "BUY",
                "qty": 100,
                "limit_px": None,
                "participation": 0.1,
                "decision_ts": ts,
                "arrival_ts": ts,
                "status": "FILLED",
                "pretrade": json.dumps({"overall": "PASS"}),
                "tca": None,
                "run_id": "TEST-RESET-RESEARCH",
                "research_mode": True,
                "gate_overall": "PASS",
                "reserve_cash_vnd": None,
                "reserve_qty": None,
            },
        )
        # dirty cash so reset is observable
        conn.execute(
            text("UPDATE risk.portfolio SET cash_vnd = 1 WHERE portfolio_id = :p"),
            {"p": pid},
        )
        repos.insert_portfolio_snapshot(
            conn,
            {
                "ts": ts,
                "portfolio_id": pid,
                "nav": Decimal("1"),
                "hhi": 0.0,
                "top1": 0.0,
                "top3": 0.0,
                "max_liq_days": None,
                "details": "{}",
            },
        )

    # without --yes → refuse
    rc = reset_main(["--portfolio", code])
    assert rc == 3
    with eng.connect() as conn:
        assert repos.load_sim_order(conn, user_oid) is not None
        cash = conn.execute(
            text("SELECT cash_vnd FROM risk.portfolio WHERE portfolio_id = :p"),
            {"p": pid},
        ).scalar()
        assert Decimal(str(cash)) == Decimal("1")

    rc = reset_main(["--portfolio", code, "--yes"])
    assert rc == 0
    with eng.connect() as conn:
        assert repos.load_sim_order(conn, user_oid) is None
        assert len(repos.load_sim_fills(conn, user_oid)) == 0
        # research kept
        assert repos.load_sim_order(conn, research_oid) is not None
        cash = conn.execute(
            text("SELECT cash_vnd FROM risk.portfolio WHERE portfolio_id = :p"),
            {"p": pid},
        ).scalar()
        assert Decimal(str(cash)) == Decimal("50000000000")
        n_snap = conn.execute(
            text(
                "SELECT count(*) FROM risk.portfolio_snapshot WHERE portfolio_id = :p"
            ),
            {"p": pid},
        ).scalar()
        assert int(n_snap or 0) == 0
        n_pos = conn.execute(
            text("SELECT count(*) FROM risk.position WHERE portfolio_id = :p"),
            {"p": pid},
        ).scalar()
        assert int(n_pos or 0) >= 3
