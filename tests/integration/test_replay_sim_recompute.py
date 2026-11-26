"""REPLAY of a FILLED order: legacy result rewritten once, then immutable.

Identical re-runs write nothing (fill ids + TCA byte-identical); a different result under
the same MODULE_LOGIC["sim"] raises SimResultDrift and leaves the DB untouched; only a
sim logic bump may rewrite (2026-11-26, order 42 TCA silently rewritten).
"""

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

from undercurrent.engine.main import persist_sim_results
from undercurrent.engine.sim_execution_module import SimExecutionModule
from undercurrent.execution.replay_semantics import (
    prepare_sim_orders_for_engine,
    replace_sim_fills_for_config,
)
from undercurrent.execution.sim_immutability import SimResultDrift, result_key
from undercurrent.execution.simulator import FillSlice, SimOrderState
from undercurrent.execution.tca import build_tca, tca_to_dict
from undercurrent.store import repositories as repos

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
SESSION = date(2026, 11, 16)
CFG_A = "cfghash_aaa111"
CFG_B = "cfghash_bbb222"


def _seed_filled_order(conn: object, *, pid: int) -> int:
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
            "status": "FILLED",
            "pretrade": json.dumps(
                {
                    "impact_bps": [16.18, 30.34],
                    "VWAP_vis": "248100.00",
                    "overall": "WARN",
                }
            ),
            "tca": json.dumps(
                {
                    "IS_bps": 1.0,
                    "tca_hash": "old_stale_hash_before_recompute",
                    "status": "FILLED",
                }
            ),
            "run_id": "OLD-RUN",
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
            "ts": decision,
            "px": Decimal("248100"),
            "qty": 200,
            "fee_vnd": Decimal("74.43"),
            "config_hash": CFG_A,
        },
    )
    return int(oid)


@pytest.mark.usefixtures("test_database")
def test_replay_filled_order_result_is_immutable(
    db_engine: Engine, test_database: str
) -> None:
    assert database_name(test_database).startswith("undercurrent_test")
    assert database_name(test_database) != "undercurrent"
    path = Path("configs/portfolio_init.yaml")
    if not path.is_file():
        pytest.skip("portfolio_init.yaml missing")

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
        assert "config_hash" in cols
        pid, _ = repos.ensure_sim_portfolio(conn, path)
        repos.ensure_instrument(conn, "VIC", "HOSE", "EQUITY")
        oid = _seed_filled_order(conn, pid=pid)

    decision = datetime(2026, 11, 16, 13, 4, 3, 386000, tzinfo=HCM)
    mid = Decimal("248000")

    def _key(sim_logic: str = "sim-execution-v2") -> dict[str, str]:
        return result_key(
            sim_logic=sim_logic,
            config_hash=CFG_A,
            pretrade_result_hash="",
            bronze_neo_fp="sha256:fixture",
        )

    def _db_state() -> tuple[str, list[int]]:
        with db_engine.connect() as conn:
            raw = conn.execute(
                text("SELECT tca::text FROM exec.sim_order WHERE order_id = :o"), {"o": oid}
            ).scalar()
            ids = [
                int(r[0])
                for r in conn.execute(
                    text(
                        "SELECT fill_id FROM exec.sim_fill WHERE order_id = :o "
                        "AND config_hash = :h ORDER BY fill_id"
                    ),
                    {"o": oid, "h": CFG_A},
                )
            ]
        return str(raw), ids

    def _run_once(*, fill_px: Decimal, key: dict[str, str] | None = None) -> str:
        with db_engine.begin() as conn:
            states = prepare_sim_orders_for_engine(
                conn,
                mode="REPLAY",
                session_date=SESSION,
                fee_rate=0.0015,
                default_rho=0.10,
            )
        by_id = {s.order_id: s for s in states}
        assert oid in by_id, "FILLED order must be reloaded on REPLAY"
        order = by_id[oid]
        assert order.status == "WORKING"
        assert order.fills == []

        sl = FillSlice(
            ts=decision,
            px=fill_px,
            qty=200,
            fee_vnd=(fill_px * Decimal(200) * Decimal("0.0015")).quantize(Decimal("0.01")),
        )
        order.fills.append(sl)
        order.filled_qty = 200
        order.status = "FILLED"
        order.p_dec = mid
        order.p_arr = mid
        tca = build_tca(
            side="BUY",
            qty=200,
            fills=order.fills,
            p_dec=mid,
            p_arr=mid,
            p_end=mid,
            status="FILLED",
            phantom_refused_qty=0,
            phantom_refused_vnd=Decimal(0),
            forecast_impact_bps=(16.18, 30.34),
        )
        sim = SimExecutionModule(portfolio_id=pid)
        sim.register(
            SimOrderState(
                order_id=order.order_id,
                symbol=order.symbol,
                side=order.side,
                qty=order.qty,
                limit_px=order.limit_px,
                rho=order.rho,
                arrival_ts=order.arrival_ts,
                decision_ts=order.decision_ts,
                status="FILLED",
                research_mode=False,
                fills=list(order.fills),
                filled_qty=200,
                reserve_cash_vnd=Decimal(0),
                reserve_qty=0,
                p_dec=mid,
                p_arr=mid,
            )
        )
        sim.fills_log.append((oid, sl))
        sim.tca_by_order[oid] = tca_to_dict(tca)

        with db_engine.begin() as conn:
            persist_sim_results(conn, sim, config_hash_s=CFG_A, result_key=key or _key())

        with db_engine.connect() as conn:
            row = repos.load_sim_order(conn, oid)
            assert row is not None
            tca_db = row["tca"] if isinstance(row["tca"], dict) else json.loads(row["tca"])
            fills = list(repos.load_sim_fills(conn, oid, config_hash=CFG_A))
            assert len(fills) == 1
            assert Decimal(str(fills[0]["px"])) == fill_px
            assert tca_db.get("tca_hash") != "old_stale_hash_before_recompute"
            return str(tca_db["tca_hash"])

    # Legacy stored result (no meta) → rewritten once, stamped with the result key
    h1 = _run_once(fill_px=Decimal("248200"))
    assert h1 != "old_stale_hash_before_recompute"
    tca1, ids1 = _db_state()
    assert '"meta"' in tca1 and "sim-execution-v2" in tca1

    # Identical re-runs → nothing rewritten (fill ids and TCA byte-identical)
    assert _run_once(fill_px=Decimal("248200")) == h1
    assert _run_once(fill_px=Decimal("248200")) == h1
    assert _db_state() == (tca1, ids1)

    # Different result under the same sim logic → SimResultDrift, DB untouched
    with pytest.raises(SimResultDrift):
        _run_once(fill_px=Decimal("248300"))
    assert _db_state() == (tca1, ids1)

    # Only a sim logic bump may rewrite
    h4 = _run_once(fill_px=Decimal("248300"), key=_key("sim-execution-v99-test"))
    assert h4 != h1
    assert _db_state()[1] != ids1

    # Different config_hash keeps a separate fill partition (like bars)
    with db_engine.begin() as conn:
        replace_sim_fills_for_config(
            conn,
            order_id=oid,
            config_hash=CFG_B,
            fills=[
                {
                    "order_id": oid,
                    "ts": decision,
                    "px": Decimal("249000"),
                    "qty": 200,
                    "fee_vnd": Decimal("74.7"),
                    "config_hash": CFG_B,
                }
            ],
        )
    with db_engine.connect() as conn:
        n_a = conn.execute(
            text("SELECT count(*) FROM exec.sim_fill WHERE order_id = :o AND config_hash = :h"),
            {"o": oid, "h": CFG_A},
        ).scalar()
        n_b = conn.execute(
            text("SELECT count(*) FROM exec.sim_fill WHERE order_id = :o AND config_hash = :h"),
            {"o": oid, "h": CFG_B},
        ).scalar()
        assert int(n_a or 0) == 1
        assert int(n_b or 0) == 1


@pytest.mark.usefixtures("test_database")
def test_live_prepare_skips_filled(db_engine: Engine, test_database: str) -> None:
    assert database_name(test_database).startswith("undercurrent_test")
    assert database_name(test_database) != "undercurrent"
    path = Path("configs/portfolio_init.yaml")
    if not path.is_file():
        pytest.skip("portfolio_init.yaml missing")

    with db_engine.begin() as conn:
        pid, _ = repos.ensure_sim_portfolio(conn, path)
        repos.ensure_instrument(conn, "VIC", "HOSE", "EQUITY")
        oid = _seed_filled_order(conn, pid=pid)
        decision = datetime(2026, 11, 16, 14, 0, tzinfo=HCM)
        wid = repos.insert_sim_order(
            conn,
            {
                "portfolio_id": pid,
                "symbol": "VIC",
                "side": "BUY",
                "qty": 100,
                "limit_px": None,
                "participation": 0.10,
                "decision_ts": decision,
                "arrival_ts": decision,
                "status": "WORKING",
                "pretrade": json.dumps({"impact_bps": [1.0, 2.0], "VWAP_vis": "248000"}),
                "tca": None,
                "run_id": "LIVE-SEED",
                "research_mode": False,
                "gate_overall": "PASS",
                "reserve_cash_vnd": Decimal("25000000"),
                "reserve_qty": None,
            },
        )

    with db_engine.begin() as conn:
        live = prepare_sim_orders_for_engine(
            conn,
            mode="LIVE",
            session_date=SESSION,
            fee_rate=0.0015,
            default_rho=0.10,
        )
    ids = {o.order_id for o in live}
    assert wid in ids
    assert oid not in ids
