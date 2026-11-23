"""DB ledger: D1 buy → D2 unsettled / D3 settled; double D1 replay stable D2 open."""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from tests.integration.conftest import database_name

from undercurrent.risk.portfolio import SimPortfolioProvider
from undercurrent.risk.portfolio_ledger import load_provider_for_session
from undercurrent.store import repositories as repos

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
INIT = Path("configs/portfolio_init.yaml")
CFG = "ledger_cfg_test"


@pytest.mark.usefixtures("test_database")
def test_ledger_t2_and_replay_stable_open(db_engine: Engine, test_database: str) -> None:
    assert database_name(test_database).startswith("undercurrent_test")
    assert database_name(test_database) != "undercurrent"
    if not INIT.is_file():
        pytest.skip("portfolio_init.yaml missing")

    seed = SimPortfolioProvider(INIT)
    seed.load()
    base_vic = seed.get().qty("VIC")  # type: ignore[union-attr]
    base_cash = seed.cash_vnd

    with db_engine.begin() as conn:
        cols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='exec' AND table_name='sim_fill'"
                )
            )
        }
        if "config_hash" not in cols:
            pytest.skip("sim_fill.config_hash missing")
        pid, _ = repos.ensure_sim_portfolio(conn, INIT)
        repos.ensure_instrument(conn, "VIC", "HOSE", "EQUITY")
        decision = datetime(2026, 11, 16, 13, 4, tzinfo=HCM)
        oid = repos.insert_sim_order(
            conn,
            {
                "portfolio_id": pid,
                "symbol": "VIC",
                "side": "BUY",
                "qty": 1000,
                "limit_px": None,
                "participation": 0.10,
                "decision_ts": decision,
                "arrival_ts": decision,
                "status": "FILLED",
                "pretrade": json.dumps({"impact_bps": [1.0, 2.0], "VWAP_vis": "248000"}),
                "tca": json.dumps({"tca_hash": "x"}),
                "run_id": "LEDGER-TEST",
                "research_mode": False,
                "gate_overall": "WARN",
                "reserve_cash_vnd": Decimal("0"),
                "reserve_qty": None,
            },
        )
        repos.insert_sim_fill(
            conn,
            {
                "order_id": oid,
                "ts": datetime(2026, 11, 16, 13, 5, tzinfo=HCM),
                "px": Decimal("248000"),
                "qty": 1000,
                "fee_vnd": Decimal("372"),
                "config_hash": CFG,
            },
        )

    with db_engine.connect() as conn:
        open_d2 = load_provider_for_session(
            conn,
            session_date=date(2026, 11, 17),
            config_hash=CFG,
            init_path=INIT,
            portfolio_id=pid,
        )
        v2 = open_d2.get()
        assert v2 is not None
        assert v2.qty("VIC") == base_vic + 1000
        h2 = next(h for h in v2.holdings if h.symbol == "VIC")
        assert h2.unsettled_qty == 1000
        assert v2.cash_vnd == base_cash - (Decimal("248000") * 1000 + Decimal("372"))

        open_d3 = load_provider_for_session(
            conn,
            session_date=date(2026, 11, 18),
            config_hash=CFG,
            init_path=INIT,
            portfolio_id=pid,
        )
        h3 = next(h for h in open_d3.get().holdings if h.symbol == "VIC")  # type: ignore[union-attr]
        assert h3.unsettled_qty == 0
        assert h3.settled_qty == base_vic + 1000

        # "Replay D1 twice" — replace fill with identical economics, D2 open unchanged
        cash_a = v2.cash_vnd
        qty_a = v2.qty("VIC")

    with db_engine.begin() as conn:
        from undercurrent.execution.replay_semantics import replace_sim_fills_for_config

        replace_sim_fills_for_config(
            conn,
            order_id=oid,
            config_hash=CFG,
            fills=[
                {
                    "order_id": oid,
                    "ts": datetime(2026, 11, 16, 13, 5, tzinfo=HCM),
                    "px": Decimal("248000"),
                    "qty": 1000,
                    "fee_vnd": Decimal("372"),
                    "config_hash": CFG,
                }
            ],
        )

    with db_engine.connect() as conn:
        open_d2_b = load_provider_for_session(
            conn,
            session_date=date(2026, 11, 17),
            config_hash=CFG,
            init_path=INIT,
            portfolio_id=pid,
        )
        v2b = open_d2_b.get()
        assert v2b is not None
        assert v2b.cash_vnd == cash_a
        assert v2b.qty("VIC") == qty_a
