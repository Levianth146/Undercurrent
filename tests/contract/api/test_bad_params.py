"""A bad query, path or body value is a 422 with a vi/en message, never a 500."""

from __future__ import annotations

import base64
import json
from typing import Any
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from undercurrent.api import deps, public_mode
from undercurrent.api.main import create_app
from undercurrent.common.settings import Settings

_DAY = "2026-11-19"
_AS_OF = f"{_DAY}T10:30:00+07:00"
_BLANK = (
    "NEO_USERNAME",
    "NEO_PASSWORD",
    "SSI_CLIENT_ID",
    "SSI_API_KEY",
    "SSI_API_SECRET",
    "SSI_PRIVATE_KEY",
    "UC_API_KEY",
    "UC_CORS_ORIGIN",
    "SENTRY_DSN_API",
)


def _cursor(payload: Any) -> str:
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()


@pytest.fixture(params=[False, True], ids=["local", "public"])
def client(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch):
    """The database session is read-only, so no case here can write."""
    url = make_url(Settings().database_url).update_query_dict(
        {"options": "-c default_transaction_read_only=on"}
    )
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.setenv("PUBLIC_READONLY", "true" if request.param else "false")
    for name in _BLANK:
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("UC_RATE_READ_PER_MIN", "1000000")
    monkeypatch.setenv("UC_RATE_COMPUTE_PER_MIN", "1000000")
    monkeypatch.setattr(public_mode, "READ_BURST", 100_000)
    monkeypatch.setattr(public_mode, "COMPUTE_BURST", 100_000)
    deps.get_engine.cache_clear()
    yield TestClient(create_app(), raise_server_exceptions=False)
    deps.get_engine.cache_clear()


def _assert_refused(r: Any, name: str, public: bool) -> None:
    assert r.status_code == 422, (r.status_code, r.text[:200])
    detail = r.json()["detail"]
    assert detail["error"] == "BAD_PARAM"
    assert name in detail["params"]
    assert name in detail["message_vi"] and name in detail["message_en"]
    assert detail["message_vi"].startswith("Tham số không hợp lệ")
    assert detail["message_en"].startswith("Invalid parameter")
    if public:
        assert r.headers["cache-control"] == "no-store"


_PRETRADE_Q = f"symbol=VIC&as_of={quote(_AS_OF)}"
_BAD_GETS: list[tuple[str, str]] = [
    *(
        (f"/v1/pretrade/{name}?symbol=VIC&as_of={quote(value)}", "as_of")
        for name in ("context", "cost-curve", "cost-surface")
        for value in (
            "garbage",
            "",
            "9999-12-31T23:59:59-12:00",
            "0001-01-01T00:00:00+07:00",
            f"{_DAY}T25:00:00+07:00",
        )
    ),
    *(
        (url.format(quote(value)), "at")
        for url in (
            "/v1/market/" + _DAY + "?at={}",
            "/v1/market/" + _DAY + "/intraday?at={}",
            "/v1/foreign/" + _DAY + "?at={}",
            "/v1/book/" + _DAY + "?at={}",
            "/v1/context?at={}",
            "/v1/risk/overview?date=" + _DAY + "&at={}",
            "/v1/portfolio/sim_default?date=" + _DAY + "&at={}",
            "/v1/portfolio/sim_default/analysis?date=" + _DAY + "&at={}",
        )
        for value in ("garbage", "25:00", "10:60", "1030", "10:30:00:00", "")
    ),
    ("/v1/sessions?cursor=2026-13-45", "cursor"),
    ("/v1/sessions?cursor=garbage", "cursor"),
    ("/v1/sim/orders?cursor=garbage", "cursor"),
    (f"/v1/sim/orders?cursor={_cursor({'order_id': 'x'})}", "cursor"),
    (f"/v1/sim/orders?cursor={_cursor({'order_id': 10**30})}", "cursor"),
    ("/v1/sim/orders/42/fills?cursor=garbage", "cursor"),
    (f"/v1/sim/orders/42/fills?cursor={_cursor({'ts': 'x', 'fill_id': 1})}", "cursor"),
    (f"/v1/sim/orders/42/fills?cursor={_cursor({'ts': _AS_OF})}", "cursor"),
    (f"/v1/foreign/{_DAY}/VIC?cursor={_cursor({'bar_end': 'x'})}", "cursor"),
    ("/v1/batch-eval/*", "run_id"),
    ("/v1/batch-eval/**x", "run_id"),
    ("/v1/batch-eval/" + "a" * 5000, "run_id"),
    (f"/v1/pretrade/cost-curve?{_PRETRADE_Q}&side=HOLD", "side"),
    (f"/v1/pretrade/cost-surface?{_PRETRADE_Q}&side=HOLD", "side"),
    *(
        (f"/v1/pretrade/cost-curve?{_PRETRADE_Q}&rho={v}", "rho")
        for v in ("nan", "inf", "-1", "0", "1.5", "abc")
    ),
    # NUL: PostgreSQL text cannot hold it.
    ("/v1/pretrade/context?symbol=%00&as_of=" + quote(_AS_OF), "symbol"),
    (f"/v1/pretrade/context?{_PRETRADE_Q}&portfolio=%00", "portfolio"),
    (f"/v1/book/{_DAY}?at=10:30&kinds=%00", "kinds"),
    (f"/v1/book/{_DAY}/timeline?symbol=VIC&config_hash=%00", "config_hash"),
    (f"/v1/bars/{_DAY}/%00", "symbol"),
    ("/v1/portfolio/%00?date=" + _DAY, "code"),
    # The framework's own refusals use the same message shape.
    ("/v1/market/not-a-date", "session_date"),
    ("/v1/sim/orders?limit=0", "limit"),
]


@pytest.mark.parametrize(("url", "name"), _BAD_GETS)
def test_a_bad_get_value_is_422(client: TestClient, url: str, name: str) -> None:
    public = client.app.state.public is not None  # type: ignore[attr-defined]
    _assert_refused(client.get(url), name, public)


_BODY = {"symbol": "VIC", "side": "BUY", "as_of": _AS_OF, "notional": "10000000000"}
_BAD_BODIES: list[tuple[str, Any]] = [
    *(("as_of", v) for v in ("garbage", "", "9999-12-31T23:59:59-12:00")),
    *(("notional", v) for v in ("garbage", "", "nan", "inf", "1e999999", "0", "-1")),
    *(("limit", v) for v in ("garbage", "nan", "-1")),
    *(("quantity", v) for v in (0, -5, 10**19)),
    *(("rho", v) for v in (-1, 0, 1.5, "abc")),
    ("symbol", "\x00"),
    ("portfolio", "\x00"),
]


@pytest.mark.parametrize(("field", "value"), _BAD_BODIES)
def test_a_bad_pretrade_body_value_is_422(client: TestClient, field: str, value: Any) -> None:
    body: dict[str, Any] = {**_BODY, field: value}
    if field == "quantity":
        del body["notional"]
    public = client.app.state.public is not None  # type: ignore[attr-defined]
    _assert_refused(client.post("/v1/pretrade", json=body), field, public)


@pytest.mark.parametrize(
    "raw",
    [
        b"{bad",
        b"\xff\xfe",
        # NaN cannot be echoed back as JSON: the refusal must not repeat the input.
        json.dumps({**_BODY, "rho": float("nan")}).encode(),
    ],
)
def test_an_unreadable_pretrade_body_is_not_500(client: TestClient, raw: bytes) -> None:
    r = client.post("/v1/pretrade", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code in {400, 422}, (r.status_code, r.text[:200])


def test_good_values_still_work(client: TestClient) -> None:
    if not client.get("/v1/sessions").json()["data"]:
        pytest.skip("database has no sessions")
    for url in (
        f"/v1/pretrade/cost-curve?{_PRETRADE_Q}&side=sell&rho=0.10",
        f"/v1/market/{_DAY}?at=9:30",
        f"/v1/foreign/{_DAY}?at=10:30",
        f"/v1/sessions?cursor={_DAY}",
        f"/v1/sim/orders?cursor={_cursor({'order_id': 1})}",
        f"/v1/sim/orders/42/fills?cursor={_cursor({'ts': _AS_OF, 'fill_id': 1})}",
    ):
        r = client.get(url)
        assert r.status_code == 200, (url, r.status_code, r.text[:200])


_FUZZ = (
    "garbage", "", "25:99", "25:00", "10", "\x00", "*", "**x", "[", "-1", "0",
    "99999999999999999999", "9999-12-31", "0001-01-01", "9999-12-31T23:59:59-12:00",
    "0001-01-01T00:00:00+07:00", "nan", "inf", "1e999", "a" * 5000, "'; --", "::",
    "10:30:00:00", "e30=", "W10=",
)  # fmt: skip
_GOOD = {
    "session_date": _DAY,
    "date": _DAY,
    "symbol": "VIC",
    "as_of": _AS_OF,
    "at": "10:30",
    "order_id": "42",
    "event_id": "1",
    "code": "sim_default",
    "run_id": "x",
}


def test_no_parameter_of_any_get_route_causes_a_500(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every parameter in the OpenAPI schema, one bad value at a time (new ones included)."""
    url = make_url(Settings().database_url).update_query_dict(
        {"options": "-c default_transaction_read_only=on"}
    )
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.setenv("PUBLIC_READONLY", "false")
    for name in _BLANK:
        monkeypatch.setenv(name, "")
    deps.get_engine.cache_clear()
    app = create_app()
    local = TestClient(app, raise_server_exceptions=False)
    failed = []
    for path, operations in app.openapi()["paths"].items():
        params = [
            p
            for p in operations.get("get", {}).get("parameters", [])
            if p["in"] in ("path", "query")
        ]
        for param in params:
            for value in _FUZZ:
                in_path = {p["name"]: _GOOD[p["name"]] for p in params if p["in"] == "path"}
                query = {
                    p["name"]: _GOOD[p["name"]]
                    for p in params
                    if p["in"] == "query" and p.get("required")
                }
                if param["in"] == "path":
                    if not value:
                        continue
                    in_path[param["name"]] = value
                else:
                    query[param["name"]] = value
                target = path.format(**{k: quote(v, safe="") for k, v in in_path.items()})
                status = local.get(target, params=query).status_code
                if status >= 500:
                    failed.append((path, param["name"], value[:30], status))
    deps.get_engine.cache_clear()
    assert failed == []
