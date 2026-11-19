"""Regression: VIC integrity at 13:04:38 reads F005 PULL from latest ENGINE_RUN.

Populates undercurrent_test the same way the engine persists book_event +
ENGINE_RUN audit (replace_book_events + append_engine_run_audit), then loads
integrity through the production query path.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.engine import Engine

from undercurrent.execution.impact import BookLevel, build_ev_profile
from undercurrent.execution.integrity import load_integrity_context
from undercurrent.execution.pretrade import (
    BookSnapshot,
    default_paths,
    load_fees,
    load_limits,
    pretrade,
)
from undercurrent.store.repositories import (
    append_engine_run_audit,
    replace_book_events_for_config,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
SESSION = date(2026, 11, 16)
CFG = "test-f006-integrity-cfg"
RUN = "REPLAY-2026-11-16-test-f006"


@pytest.mark.usefixtures("test_database")
def test_vic_integrity_from_latest_engine_run(db_engine: Engine) -> None:
    pull_ts = datetime(2026, 11, 16, 13, 4, 37, 900000, tzinfo=HCM)
    as_of = datetime(2026, 11, 16, 13, 4, 38, tzinfo=HCM)
    # Persist like engine: replace scope is (session_date, config_hash) — a later
    # write fully replaces the prior run's rows. ENGINE_RUN audit names the run_id
    # stamped on the surviving rows.
    with db_engine.begin() as conn:
        replace_book_events_for_config(
            conn,
            session_date=SESSION,
            config_hash=CFG,
            run_id="REPLAY-old",
            rows=[
                {
                    "ts": pull_ts,
                    "symbol": "VIC",
                    "kind": "PULL",
                    "side": "ASK",
                    "price": Decimal("248300"),
                    "qty": 9999,
                    "details": {"net_cancel": 9999, "qty_vnd": 1.0},
                    "session_date": SESSION,
                    "config_hash": CFG,
                    "run_id": "REPLAY-old",
                }
            ],
        )
        append_engine_run_audit(
            conn,
            session_date="2026-11-16",
            after_state={
                "run_id": "REPLAY-old",
                "config_hash": CFG,
                "session_date": "2026-11-16",
                "book_events_count": 1,
            },
        )
    with db_engine.begin() as conn:
        # Latest engine write replaces all rows for this config_hash
        replace_book_events_for_config(
            conn,
            session_date=SESSION,
            config_hash=CFG,
            run_id=RUN,
            rows=[
                {
                    "ts": pull_ts,
                    "symbol": "VIC",
                    "kind": "PULL",
                    "side": "ASK",
                    "price": Decimal("248300"),
                    "qty": 6900,
                    "details": {
                        "event_note": 2464,
                        "net_cancel": 6700,
                        "qty_vnd": 1713270000.0,
                    },
                    "session_date": SESSION,
                    "config_hash": CFG,
                    "run_id": RUN,
                }
            ],
        )
        append_engine_run_audit(
            conn,
            session_date="2026-11-16",
            after_state={
                "run_id": RUN,
                "config_hash": CFG,
                "session_date": "2026-11-16",
                "book_events_count": 1,
            },
        )

    with db_engine.connect() as conn:
        integ = load_integrity_context(
            conn,
            symbol="VIC",
            side="BUY",
            as_of=as_of,
            session_date=SESSION,
            config_hash=CFG,
        )

    assert integ.available is True
    assert integ.visible_depth_unreliable is True
    assert integ.wall_qty_t0 == 6900
    assert integ.wall_vnd_t0 == Decimal("1713270000")
    assert integ.net_cancelled_qty == 6700
    assert integ.net_cancelled_vnd == Decimal("1663610000")
    assert integ.pulled_qty == 6700  # §C6a alias = NetCancel

    lp, fp, _ = default_paths()
    limits, fees = load_limits(lp), load_fees(fp)
    book = BookSnapshot(
        exchange_ts=as_of,
        recv_ts=as_of,
        phase="CONT_PM",
        bids=(BookLevel(Decimal("248000"), 1000),),
        asks=(
            BookLevel(Decimal("248100"), 200),
            BookLevel(Decimal("248200"), 400),
            BookLevel(Decimal("248400"), 100),
        ),
        ceil_px=Decimal("272900"),
        floor_px=Decimal("223300"),
    )
    r = pretrade(
        symbol="VIC",
        side="BUY",
        notional_vnd=Decimal("10000000000"),
        as_of=as_of,
        book=book,
        adv20_vnd=Decimal("500000000000"),
        sigma_d=0.02,
        ev=build_ev_profile(
            prior_session_slot_vols={i: [1e6] for i in range(10)},
            n_prior_sessions=5,
            adv20_shares=2e6,
        ),
        integrity=integ,
        portfolio=None,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )
    assert r.integrity["visible_depth_unreliable"] is True
    assert r.integrity["wall_qty_t0"] == 6900
    assert r.integrity["wall_vnd_t0"] == "1713270000"
    assert r.integrity["net_cancelled_qty"] == 6700
    assert r.integrity["net_cancelled_vnd"] == "1663610000"
    assert r.integrity["pulled_qty"] == 6700
    assert r.integrity["pulled_vnd"] == "1663610000"
    from undercurrent.execution.format_out import result_to_json

    j = result_to_json(r)
    assert j["cost_vnd"][0] is not None and "." not in j["cost_vnd"][0]
    assert j["integrity"]["net_cancelled_vnd"] == "1663610000"
    assert j["integrity"]["wall_vnd_t0"] == "1713270000"
    assert "VISIBLE_DEPTH_UNRELIABLE" in r.flags
    dq = next(c for c in r.checks if c.name == "DATA_QUALITY")
    assert dq.severity == "WARN"


@pytest.mark.usefixtures("test_database")
def test_integrity_unavailable_without_engine_run(db_engine: Engine) -> None:
    as_of = datetime(2026, 11, 16, 13, 4, 38, tzinfo=HCM)
    with db_engine.connect() as conn:
        integ = load_integrity_context(
            conn,
            symbol="VIC",
            side="BUY",
            as_of=as_of,
            session_date=SESSION,
            config_hash="no-such-cfg",
        )
    assert integ.available is False
    lp, fp, _ = default_paths()
    limits, fees = load_limits(lp), load_fees(fp)
    r = pretrade(
        symbol="VIC",
        side="BUY",
        quantity=100,
        as_of=as_of,
        book=BookSnapshot(
            exchange_ts=as_of,
            recv_ts=as_of,
            phase="CONT_PM",
            bids=(BookLevel(Decimal("100"), 100),),
            asks=(BookLevel(Decimal("101"), 100),),
            ceil_px=Decimal("110"),
            floor_px=Decimal("90"),
        ),
        adv20_vnd=Decimal("1e12"),
        sigma_d=0.02,
        integrity=integ,
        portfolio=None,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )
    assert "INTEGRITY_UNAVAILABLE" in r.flags
    assert next(c for c in r.checks if c.name == "DATA_QUALITY").severity == "WARN"
