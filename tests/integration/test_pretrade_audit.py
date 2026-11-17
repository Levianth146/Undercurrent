"""CLI --record → ops.audit_log (skips if DB unavailable)."""

from __future__ import annotations

import pytest


def test_pretrade_record_inserts_audit_row() -> None:
    try:
        from sqlalchemy import text

        from undercurrent.store.db import make_engine

        engine = make_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"test DB unavailable: {e}")

    from datetime import datetime
    from decimal import Decimal
    from zoneinfo import ZoneInfo

    from undercurrent.execution.impact import BookLevel, build_ev_profile
    from undercurrent.execution.pretrade import (
        BookSnapshot,
        default_paths,
        load_fees,
        load_limits,
        pretrade,
        record,
    )

    HCM = ZoneInfo("Asia/Ho_Chi_Minh")
    lp, fp, _ = default_paths()
    limits, fees = load_limits(lp), load_fees(fp)
    ts = datetime(2026, 11, 16, 10, 0, tzinfo=HCM)
    book = BookSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        phase="CONT_AM",
        bids=(BookLevel(Decimal("100"), 100),),
        asks=(BookLevel(Decimal("101"), 100),),
        ceil_px=Decimal("110"),
        floor_px=Decimal("90"),
    )
    r = pretrade(
        symbol="VIC",
        side="BUY",
        quantity=100,
        as_of=ts,
        book=book,
        adv20_vnd=Decimal("1e12"),
        sigma_d=0.02,
        ev=build_ev_profile(
            prior_session_slot_vols={}, n_prior_sessions=0, adv20_shares=1e6
        ),
        portfolio=None,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )
    with engine.begin() as conn:
        before = conn.execute(
            text("SELECT COUNT(*) FROM ops.audit_log WHERE action='PRETRADE'")
        ).scalar()
        record(r, conn=conn, run_context={"test": True})
        after = conn.execute(
            text("SELECT COUNT(*) FROM ops.audit_log WHERE action='PRETRADE'")
        ).scalar()
    assert after == (before or 0) + 1
