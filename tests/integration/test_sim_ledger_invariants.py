"""DQ ERROR for overnight day-order WORKING / orphan reserves."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from undercurrent.dq.checks.sim_ledger import check_sim_ledger_invariants


@pytest.mark.integration
def test_overnight_day_order_emits_error(db_engine) -> None:
    from sqlalchemy import text

    d = date(2099, 7, 2)
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO ref.instrument (symbol, exchange, instrument_type)
                VALUES ('ZZTEST', 'HOSE', 'EQUITY')
                ON CONFLICT (symbol) DO NOTHING
                """
            )
        )
        conn.execute(text("DELETE FROM exec.sim_order WHERE symbol = 'ZZTEST'"))
        conn.execute(
            text(
                """
                INSERT INTO exec.sim_order (
                  symbol, side, qty, decision_ts, arrival_ts, status, pretrade,
                  run_id, is_simulated, research_mode, reserve_cash_vnd
                ) VALUES (
                  'ZZTEST', 'BUY', 100,
                  :dts, :ats, 'WORKING', CAST(:pt AS jsonb),
                  'REPLAY-test', TRUE, FALSE, 1e9
                )
                """
            ),
            {
                "dts": datetime(2099, 7, 1, 3, 0, tzinfo=UTC),
                "ats": datetime(2099, 7, 1, 3, 0, tzinfo=UTC),
                "pt": "{}",
            },
        )
    with db_engine.connect() as conn:
        issues = check_sim_ledger_invariants(conn, session_date=d)
    types = {i.issue_type for i in issues}
    assert "OVERNIGHT_DAY_ORDER" in types
    with db_engine.begin() as conn:
        conn.execute(text("DELETE FROM exec.sim_order WHERE symbol = 'ZZTEST'"))


@pytest.mark.integration
def test_gtc_overnight_is_not_error(db_engine) -> None:
    from sqlalchemy import text

    d = date(2099, 7, 4)
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO ref.instrument (symbol, exchange, instrument_type)
                VALUES ('ZZGTC', 'HOSE', 'EQUITY')
                ON CONFLICT (symbol) DO NOTHING
                """
            )
        )
        conn.execute(
            text("DELETE FROM exec.sim_order WHERE symbol IN ('ZZGTC', 'ZZTEST')")
        )
        conn.execute(
            text(
                """
                INSERT INTO exec.sim_order (
                  symbol, side, qty, decision_ts, arrival_ts, status, pretrade,
                  run_id, is_simulated, research_mode, reserve_cash_vnd
                ) VALUES (
                  'ZZGTC', 'BUY', 100,
                  :dts, :ats, 'WORKING', CAST(:pt AS jsonb),
                  'REPLAY-test', TRUE, FALSE, 1e9
                )
                """
            ),
            {
                "dts": datetime(2099, 7, 3, 3, 0, tzinfo=UTC),
                "ats": datetime(2099, 7, 3, 3, 0, tzinfo=UTC),
                "pt": '{"gtc": true}',
            },
        )
    with db_engine.connect() as conn:
        issues = check_sim_ledger_invariants(conn, session_date=d)
    gtc_hits = [
        i
        for i in issues
        if i.issue_type == "OVERNIGHT_DAY_ORDER"
        and str(i.symbol or "").startswith("ZZGTC")
    ]
    assert gtc_hits == [], gtc_hits
    with db_engine.begin() as conn:
        conn.execute(text("DELETE FROM exec.sim_order WHERE symbol = 'ZZGTC'"))
