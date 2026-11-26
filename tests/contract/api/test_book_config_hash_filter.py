"""Bug 3 — book endpoints / report show only the current engine config_hash."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import create_engine, text

from undercurrent.analytics.book_report import _load_from_db
from undercurrent.common.settings import get_settings
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.store.repositories import replace_book_events_for_config


def _engine():
    return create_engine(str(get_settings().database_url))


@pytest.mark.asyncio
async def test_book_day_only_current_config_hash(api_client) -> None:
    """Two config_hash runs for one day → only current engine hash is listed."""
    d = date(2099, 6, 1)
    current = active_engine_config_hash()
    stale = "stale_book_cfg_hash_v2_zzzz"
    assert current != stale
    eng = _engine()

    ts = datetime(2099, 6, 1, 3, 0, tzinfo=UTC)
    with eng.begin() as conn:
        conn.execute(
            text("DELETE FROM analytics.book_event WHERE session_date = :d"),
            {"d": d},
        )
        for chash, qty in ((stale, 111), (current, 222)):
            replace_book_events_for_config(
                conn,
                session_date=d,
                config_hash=chash,
                run_id=f"REPLAY-{d.isoformat()}-{chash[:8]}",
                rows=[
                    {
                        "ts": ts,
                        "symbol": "FPT",
                        "kind": "PULL",
                        "side": "BID",
                        "price": 45000,
                        "qty": qty,
                        "details": {"net_cancel": qty, "at_touch": True},
                        "session_date": d,
                        "config_hash": chash,
                        "run_id": f"REPLAY-{d.isoformat()}-{chash[:8]}",
                    }
                ],
            )

    r = await api_client.get(
        f"/v1/book/{d.isoformat()}",
        params={"at": "10:00", "whole_day": "true"},
    )
    assert r.status_code == 200, r.text
    data = (r.json().get("data") or {})
    events = data.get("events") or []
    qtys = {int(e["qty"]) for e in events if e.get("symbol") == "FPT"}
    assert 222 in qtys
    assert 111 not in qtys

    with eng.connect() as conn:
        stale_id = conn.execute(
            text(
                "SELECT event_id FROM analytics.book_event "
                "WHERE session_date = :d AND config_hash = :h LIMIT 1"
            ),
            {"d": d, "h": stale},
        ).scalar_one()
        cur_id = conn.execute(
            text(
                "SELECT event_id FROM analytics.book_event "
                "WHERE session_date = :d AND config_hash = :h LIMIT 1"
            ),
            {"d": d, "h": current},
        ).scalar_one()

    r404 = await api_client.get(f"/v1/book/events/{stale_id}")
    assert r404.status_code == 404
    r200 = await api_client.get(f"/v1/book/events/{cur_id}")
    assert r200.status_code == 200

    with eng.begin() as conn:
        conn.execute(
            text("DELETE FROM analytics.book_event WHERE session_date = :d"),
            {"d": d},
        )


def test_book_report_load_filters_config_hash() -> None:
    """book_report._load_from_db ignores non-current config_hash rows."""
    d = date(2099, 6, 2)
    current = active_engine_config_hash()
    stale = "stale_book_cfg_hash_v3_yyyy"
    ts = datetime(2099, 6, 2, 3, 0, tzinfo=UTC)
    eng = _engine()
    with eng.begin() as conn:
        conn.execute(
            text("DELETE FROM analytics.book_event WHERE session_date = :d"),
            {"d": d},
        )
        for chash, qty in ((stale, 11), (current, 22)):
            replace_book_events_for_config(
                conn,
                session_date=d,
                config_hash=chash,
                run_id=f"REPLAY-{chash[:8]}",
                rows=[
                    {
                        "ts": ts,
                        "symbol": "VHM",
                        "kind": "PULL",
                        "side": "ASK",
                        "price": 60000,
                        "qty": qty,
                        "details": {},
                        "session_date": d,
                        "config_hash": chash,
                        "run_id": f"REPLAY-{chash[:8]}",
                    }
                ],
            )

    loaded = _load_from_db(d.isoformat())
    assert loaded is not None
    qtys = {int(e["qty"]) for e in loaded["events"]}
    assert qtys == {22}

    with eng.begin() as conn:
        conn.execute(
            text("DELETE FROM analytics.book_event WHERE session_date = :d"),
            {"d": d},
        )
