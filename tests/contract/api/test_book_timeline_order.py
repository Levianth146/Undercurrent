"""Book timeline markers that share a timestamp keep one order (event_id)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.main import create_app
from undercurrent.common.settings import get_settings
from undercurrent.execution.integrity import active_engine_config_hash

_DAY = "2099-06-02"


def test_markers_with_equal_timestamps_are_ordered_by_event_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rows are stored with the higher id first; nothing is committed."""
    monkeypatch.setenv("UC_API_KEY", "")
    monkeypatch.setenv("PUBLIC_READONLY", "false")
    engine = create_engine(str(get_settings().database_url))
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            for event_id in (990000000002, 990000000003, 990000000001):
                conn.execute(
                    text(
                        "INSERT INTO analytics.book_event (event_id, ts, symbol, kind, side,"
                        " price, qty, details, session_date, config_hash, run_id)"
                        " VALUES (:id, '2099-06-02T03:00:00Z', 'ZZZ', 'PULL', 'BID', 1000,"
                        " 100, '{}'::jsonb, :d, :h, 'REPLAY-order-test')"
                    ),
                    {"id": event_id, "d": _DAY, "h": active_engine_config_hash()},
                )

            def _same_transaction() -> Iterator[Connection]:
                yield conn

            app = create_app()
            app.dependency_overrides[db_conn] = _same_transaction
            r = TestClient(app).get(f"/v1/book/{_DAY}/timeline?symbol=ZZZ")
            assert r.status_code == 200, r.text[:300]
            ids = [m["event_id"] for m in r.json()["data"]["markers"]]
            assert ids == [990000000001, 990000000002, 990000000003]
        finally:
            tx.rollback()
            engine.dispose()
