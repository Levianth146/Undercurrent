"""Public mode against a database session that cannot write: every allowed route works.

Postgres enforces read-only here (``default_transaction_read_only=on``), so any write
hidden in an allowed route would fail the request instead of reaching the data.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from undercurrent.api import deps
from undercurrent.api.main import create_app
from undercurrent.api.public_mode import COMPUTE_ROUTES, READ_ROUTES
from undercurrent.common.settings import Settings

_DAY = "2026-11-19"
_AS_OF = f"{_DAY}T10:30:00%2B07:00"
_PRETRADE = {
    "symbol": "VIC",
    "side": "BUY",
    "as_of": f"{_DAY}T10:30:00+07:00",
    "notional": "10000000000",
}


def _client(monkeypatch: pytest.MonkeyPatch, *, public: bool) -> TestClient:
    url = make_url(Settings().database_url).update_query_dict(
        {"options": "-c default_transaction_read_only=on"}
    )
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.setenv("PUBLIC_READONLY", "true" if public else "false")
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
    deps.get_engine.cache_clear()
    return TestClient(create_app(), raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _fresh_engine() -> Iterator[None]:
    yield
    deps.get_engine.cache_clear()


def _data(client: TestClient, path: str) -> Any:
    r = client.get(path)
    assert r.status_code == 200, (path, r.status_code, r.text[:300])
    return r.json()["data"]


def _urls(client: TestClient) -> dict[str, str]:
    """One concrete URL per allowed GET template, using ids that exist in the database."""
    book = _data(client, f"/v1/book/{_DAY}?at=14:30")
    events = book.get("events") or []
    runs = _data(client, "/v1/batch-eval").get("runs") or []
    q = f"symbol=VIC&as_of={_AS_OF}"
    urls = {
        "/v1/bars/{session_date}/{symbol}": f"/v1/bars/{_DAY}/VIC",
        "/v1/batch-eval": "/v1/batch-eval",
        "/v1/book/{session_date}": f"/v1/book/{_DAY}?at=10:30",
        "/v1/book/{session_date}/terrain": f"/v1/book/{_DAY}/terrain?symbol=VIC",
        "/v1/book/{session_date}/timeline": f"/v1/book/{_DAY}/timeline?symbol=VIC",
        "/v1/calendar": "/v1/calendar",
        "/v1/context": f"/v1/context?session_date={_DAY}&at=10:30",
        "/v1/dq/{session_date}": f"/v1/dq/{_DAY}",
        "/v1/foreign/{session_date}": f"/v1/foreign/{_DAY}?at=10:30",
        "/v1/foreign/{session_date}/{symbol}": f"/v1/foreign/{_DAY}/VIC",
        "/v1/health": "/v1/health",
        "/v1/landing": "/v1/landing",
        "/v1/market/{session_date}": f"/v1/market/{_DAY}?at=10:30",
        "/v1/market/{session_date}/intraday": f"/v1/market/{_DAY}/intraday?at=10:30",
        "/v1/method/examples": "/v1/method/examples",
        "/v1/mode": "/v1/mode",
        "/v1/orders/{order_id}/lifecycle": "/v1/orders/42/lifecycle",
        "/v1/portfolio/{code}": f"/v1/portfolio/sim_default?date={_DAY}&at=10:30",
        "/v1/portfolio/{code}/analysis": (
            f"/v1/portfolio/sim_default/analysis?date={_DAY}&at=10:30"
        ),
        "/v1/portfolios": "/v1/portfolios",
        "/v1/pretrade/context": f"/v1/pretrade/context?{q}",
        "/v1/pretrade/cost-curve": f"/v1/pretrade/cost-curve?{q}",
        "/v1/pretrade/cost-surface": f"/v1/pretrade/cost-surface?{q}",
        "/v1/risk/overview": f"/v1/risk/overview?date={_DAY}&at=10:30",
        "/v1/sessions": "/v1/sessions",
        "/v1/sim/orders": "/v1/sim/orders",
        "/v1/sim/orders/{order_id}": "/v1/sim/orders/42",
        "/v1/sim/orders/{order_id}/fills": "/v1/sim/orders/42/fills",
        "/v1/symbols": "/v1/symbols",
    }
    if events:
        urls["/v1/book/events/{event_id}"] = f"/v1/book/events/{events[0]['event_id']}"
    if runs:
        urls["/v1/batch-eval/{run_id}"] = f"/v1/batch-eval/{runs[0]['run_id']}"
    return urls


def test_every_allowed_route_works_without_write_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client(monkeypatch, public=True)
    if not _data(client, "/v1/sessions"):
        pytest.skip("database has no sessions")
    urls = _urls(client)
    allowed_gets = {p for m, p in READ_ROUTES | COMPUTE_ROUTES if m == "GET"}
    assert allowed_gets == set(urls), "give every allowed GET route a URL here"
    failed = {}
    for template, url in urls.items():
        r = client.get(url)
        if r.status_code != 200:
            failed[template] = (r.status_code, r.text[:200])
    assert failed == {}
    r = client.post("/v1/pretrade", json=_PRETRADE)
    assert r.status_code == 200, r.text[:300]
    assert r.json()["data"]["result_hash"]


def test_control_local_pretrade_does_write(monkeypatch: pytest.MonkeyPatch) -> None:
    """Same read-only session, public mode off: the audit insert is refused."""
    client = _client(monkeypatch, public=False)
    if not _data(client, "/v1/sessions"):
        pytest.skip("database has no sessions")
    assert client.post("/v1/pretrade", json=_PRETRADE).status_code == 500
