"""Public mode caching: only a locked day's data may be cached; everything else is no-store."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from tests.contract.api.test_public_readonly_db import (
    _DAY,
    _PRETRADE,
    _client,
    _data,
    _fresh_engine,  # noqa: F401  (autouse fixture)
    _urls,
)

from undercurrent.api.public_mode import LOCKED_DAY_CACHE_CONTROL, LOCKED_DAY_ROUTES

_ORIGIN = "https://web.example.com"
_DAY_TEMPLATES = {
    "/v1/bars/{session_date}/{symbol}",
    "/v1/book/{session_date}",
    "/v1/book/{session_date}/terrain",
    "/v1/book/{session_date}/timeline",
    "/v1/dq/{session_date}",
    "/v1/foreign/{session_date}",
    "/v1/foreign/{session_date}/{symbol}",
    "/v1/market/{session_date}",
    "/v1/market/{session_date}/intraday",
    "/v1/pretrade/context",
    "/v1/pretrade/cost-curve",
    "/v1/pretrade/cost-surface",
    "/v1/risk/overview",
}


def _with_data(client: TestClient) -> dict[str, str]:
    if not _data(client, "/v1/sessions"):
        pytest.skip("database has no sessions")
    return _urls(client)


def _lock(client: TestClient, *days: str, run_id: str = "REPLAY-test-run") -> None:
    client.app.state.public.locked_days = dict.fromkeys(days, run_id)  # type: ignore[attr-defined]


def test_the_cached_routes_are_exactly_the_day_routes() -> None:
    assert set(LOCKED_DAY_ROUTES) == _DAY_TEMPLATES
    # Browsers revalidate every time; only the shared (purgeable) cache keeps a day.
    assert LOCKED_DAY_CACHE_CONTROL == "public, max-age=0, must-revalidate, s-maxage=2592000"


def test_locked_days_come_from_the_lock_file(monkeypatch: pytest.MonkeyPatch) -> None:
    state = _client(monkeypatch, public=True).app.state.public  # type: ignore[attr-defined]
    lock = json.loads(Path("docs/locks/hashes_lock.json").read_text())
    expected = {
        day: entry["provenance"]["run_id"] for day, entry in lock.items() if day[:2] == "20"
    }
    assert _DAY in expected
    assert state.locked_days == expected


@pytest.mark.parametrize(
    "entry",
    [{}, {"provenance": {}}, {"provenance": {"run_id": 'x"y'}}, "not-an-object"],
)
def test_a_day_without_a_usable_run_id_is_not_cached(
    monkeypatch: pytest.MonkeyPatch, entry: object
) -> None:
    monkeypatch.setattr(
        "undercurrent.api.public_mode.load_lock", lambda: {_DAY: entry}
    )
    state = _client(monkeypatch, public=True).app.state.public  # type: ignore[attr-defined]
    assert state.locked_days == {}


def test_the_etag_names_the_lock_run_id_and_changes_with_a_relock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client(monkeypatch, public=True)
    url = _with_data(client)["/v1/market/{session_date}"]
    _lock(client, _DAY, run_id="REPLAY-2026-11-19-aaaa-bbbb")
    old = client.get(url)
    assert re.fullmatch(r'"REPLAY-2026-11-19-aaaa-bbbb\.[0-9a-f]{32}"', old.headers["etag"])
    _lock(client, _DAY, run_id="REPLAY-2026-11-19-cccc-bbbb")
    new = client.get(url, headers={"If-None-Match": old.headers["etag"]})
    assert new.status_code == 200 and new.content == old.content
    assert new.headers["etag"].startswith('"REPLAY-2026-11-19-cccc-bbbb.')
    # The same run id with another response body is another tag too.
    other = client.get(url.replace("10%3A30", "11:25").replace("at=10:30", "at=11:25"))
    assert other.headers["etag"].split(".")[1] != new.headers["etag"].split(".")[1]


def test_locked_day_responses_are_cacheable_with_a_stable_etag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client(monkeypatch, public=True)
    urls = _with_data(client)
    _lock(client, _DAY)
    wrong = {}
    for template in sorted(_DAY_TEMPLATES):
        url = urls[template]
        first, second = client.get(url), client.get(url)
        etag = first.headers.get("etag")
        got = (first.status_code, first.headers.get("cache-control"), bool(etag))
        if got != (200, LOCKED_DAY_CACHE_CONTROL, True) or second.headers.get("etag") != etag:
            wrong[template] = (*got, first.json().get("quality"), second.headers.get("etag"))
    assert wrong == {}


@pytest.mark.parametrize("prefix", ["", "W/"])  # a proxy that compresses weakens the tag
def test_a_matching_if_none_match_gets_304_without_a_body(
    monkeypatch: pytest.MonkeyPatch, prefix: str
) -> None:
    client = _client(monkeypatch, public=True)
    url = _with_data(client)["/v1/market/{session_date}"]
    _lock(client, _DAY)
    etag = client.get(url).headers["etag"]
    r = client.get(url, headers={"If-None-Match": f'"other", {prefix}{etag}'})
    assert (r.status_code, r.content) == (304, b"")
    assert r.headers["etag"] == etag
    assert r.headers["cache-control"] == LOCKED_DAY_CACHE_CONTROL
    stale = client.get(url, headers={"If-None-Match": '"other"'})
    assert stale.status_code == 200 and stale.content


def test_cached_and_304_responses_keep_the_cors_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "tests.contract.api.test_public_readonly_db.create_app",
        _create_app_with_origin(monkeypatch),
    )
    client = _client(monkeypatch, public=True)
    url = _with_data(client)["/v1/market/{session_date}"]
    _lock(client, _DAY)
    first = client.get(url, headers={"Origin": _ORIGIN})
    again = client.get(url, headers={"Origin": _ORIGIN, "If-None-Match": first.headers["etag"]})
    assert again.status_code == 304
    for r in (first, again):
        assert r.headers["access-control-allow-origin"] == _ORIGIN
        assert "origin" in r.headers["vary"].lower()


def _create_app_with_origin(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    from undercurrent.api.main import create_app

    def build():  # type: ignore[no-untyped-def]
        monkeypatch.setenv("UC_CORS_ORIGIN", _ORIGIN)
        return create_app()

    return build


def test_a_day_that_is_not_locked_is_no_store(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(monkeypatch, public=True)
    urls = _with_data(client)
    _lock(client, "2000-01-03")
    wrong = {}
    for template in sorted(_DAY_TEMPLATES):
        r = client.get(urls[template])
        got = (r.status_code, r.headers.get("cache-control"), r.headers.get("etag"))
        if got != (200, "no-store", None):
            wrong[template] = got
    assert wrong == {}


def test_today_is_no_store_even_if_the_lock_file_lists_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client(monkeypatch, public=True)
    _with_data(client)
    monkeypatch.setattr(
        "undercurrent.api.public_mode._today_vn",
        lambda: datetime(2026, 11, 19, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")).date(),
    )
    _lock(client, _DAY)
    assert client.get(f"/v1/market/{_DAY}?at=10:30").headers["cache-control"] == "no-store"


def test_a_locked_day_without_data_is_no_store(monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty answer (database behind the lock file) must not stick in a cache."""
    client = _client(monkeypatch, public=True)
    _with_data(client)
    _lock(client, "2000-01-03")
    r = client.get("/v1/book/2000-01-03?at=10:30")
    assert r.status_code == 200 and r.json()["quality"] == "NO_DATA"
    assert r.headers["cache-control"] == "no-store"
    assert "etag" not in r.headers


def test_every_other_response_is_no_store(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(monkeypatch, public=True)
    urls = _with_data(client)
    _lock(client, _DAY)
    wrong = {}
    for template, url in sorted(urls.items()):
        if template in _DAY_TEMPLATES:
            continue
        r = client.get(url)
        if (r.headers.get("cache-control"), r.headers.get("etag")) != ("no-store", None):
            wrong[template] = (r.status_code, r.headers.get("cache-control"))
    assert wrong == {}
    refused_or_failed = [
        client.post("/v1/pretrade", json=_PRETRADE),
        client.post("/v1/sim/orders", json={}),
        client.get("/v1/pipeline"),
        client.get("/v1/nope"),
        client.get(f"/v1/risk/overview?date={_DAY}&portfolio=missing"),
        client.get("/v1/risk/overview?date=not-a-date"),
    ]
    assert [r.headers.get("cache-control") for r in refused_or_failed] == ["no-store"] * 6


def test_the_day_of_as_of_is_read_in_vietnam_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """2026-11-18T20:00Z is already 2026-11-19 in Vietnam."""
    client = _client(monkeypatch, public=True)
    _with_data(client)
    _lock(client, "2026-11-18")
    r = client.get(f"/v1/pretrade/context?symbol=VIC&as_of={_DAY}T10:30:00%2B07:00")
    assert r.headers["cache-control"] == "no-store"
    _lock(client, _DAY)
    r = client.get("/v1/pretrade/context?symbol=VIC&as_of=2026-11-19T03:30:00Z")
    assert r.headers["cache-control"] == LOCKED_DAY_CACHE_CONTROL


def test_local_mode_sets_no_cache_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(monkeypatch, public=False)
    _with_data(client)
    r = client.get(f"/v1/market/{_DAY}?at=10:30")
    assert "cache-control" not in r.headers and "etag" not in r.headers
