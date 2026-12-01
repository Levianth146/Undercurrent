"""``/v1/market/{date}`` on a restored public database: under 2 s on the heaviest days.

Opt-in, because it needs a database restored from a public dump:
``UC_PERF_DATABASE_URL=postgresql+psycopg://... uv run pytest -m slow <this file>``.
Use the read-only role, so its statement timeout applies as it does in production.
"""

from __future__ import annotations

import os
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from undercurrent.api import deps
from undercurrent.api.main import create_app

_URL = os.environ.get("UC_PERF_DATABASE_URL", "")
_LIMIT_SEC = 2.0

pytestmark = [
    pytest.mark.slow,
    pytest.mark.integration,
    pytest.mark.skipif(not _URL, reason="set UC_PERF_DATABASE_URL to a restored public DB"),
]


def _heavy_days() -> list[str]:
    """The day with the most futures frames, and the latest day (most chunks before it)."""
    engine = create_engine(_URL)
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    WITH n AS (
                      SELECT session_date, count(*) AS frames
                      FROM deriv.future_snapshot GROUP BY session_date
                    )
                    SELECT (SELECT session_date FROM n ORDER BY frames DESC LIMIT 1),
                           (SELECT max(session_date) FROM n)
                    """
                )
            ).one()
    finally:
        engine.dispose()
    return sorted({d.isoformat() for d in row if d is not None})


def test_market_strip_under_two_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", _URL)
    monkeypatch.setenv("PUBLIC_READONLY", "true")
    for name in (
        "NEO_USERNAME",
        "NEO_PASSWORD",
        "SSI_CLIENT_ID",
        "SSI_API_KEY",
        "SSI_API_SECRET",
        "SSI_PRIVATE_KEY",
        "UC_API_KEY",
        "UC_CORS_ORIGIN",
        "SENTRY_DSN_API",
    ):
        monkeypatch.setenv(name, "")
    days = _heavy_days()
    assert days, "database has no futures frames"
    deps.get_engine.cache_clear()
    slow: dict[str, float] = {}
    try:
        client = TestClient(create_app(), raise_server_exceptions=False)
        for day in days:
            for query in ("?at=10:30", "?at=13:30", "?at=14:45", ""):
                url = f"/v1/market/{day}{query}"
                started = time.perf_counter()
                response = client.get(url)
                elapsed = time.perf_counter() - started
                print(f"{url} {response.status_code} {elapsed:.2f}s")
                assert response.status_code == 200, (url, response.text[:300])
                assert response.json()["quality"] == "OK", url
                if elapsed >= _LIMIT_SEC:
                    slow[url] = round(elapsed, 2)
    finally:
        deps.get_engine.cache_clear()
    assert slow == {}
