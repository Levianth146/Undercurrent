"""Root pytest hooks: Hypothesis profiles, markers, xdist helpers."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
import sentry_sdk
from hypothesis import HealthCheck, settings
from sentry_sdk.transport import HttpTransportCore

# --- Sentry isolation ---------------------------------------------------------
# api/main.py builds the app, and so initializes Sentry, when imported: during
# collection, before PYTEST_CURRENT_TEST exists. Env vars win over .env files, so
# blank every DSN before any test module is imported; child processes inherit this.
_SENTRY_DSN_ENV = {
    "SENTRY_DSN",  # read by sentry_sdk itself when no dsn is passed
    "SENTRY_DSN_API",
    "SENTRY_DSN_CYCLE",
    "SENTRY_DSN_COLLECTOR",
    "VITE_SENTRY_DSN_WEB",
}
for _name in _SENTRY_DSN_ENV | {k for k in os.environ if k.startswith("SENTRY_DSN")}:
    os.environ[_name] = ""


def _refuse_network_transport(*_args: object, **_kwargs: object) -> None:
    raise RuntimeError("tests must not open a Sentry network transport")


HttpTransportCore.__init__ = _refuse_network_transport  # type: ignore[method-assign]


def pytest_collection_finish(session: pytest.Session) -> None:
    if sentry_sdk.get_client().is_active():
        pytest.exit("a Sentry client is active after test collection", returncode=3)


@pytest.fixture(autouse=True)
def _no_active_sentry_client() -> Iterator[None]:
    yield
    assert not sentry_sdk.get_client().is_active(), "test left a Sentry client active"


# --- Hypothesis profiles (item 3) -------------------------------------------
settings.register_profile(
    "dev",
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile(
    "ci",
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))

# Snapshot live DB URL before any itest fixture can rewrite DATABASE_URL.
_LIVE_DATABASE_URL: str | None = None

# Unit modules that read bronze_slice / large fixtures (not under tests/integration/).
_BRONZE_HEAVY_UNIT = {
    "test_accepted_cache_memory.py",
    "test_ingest_dry_run.py",
    "test_unsupported_topic.py",
    "test_rest_snapshot_oi.py",
}


def pytest_configure(config: pytest.Config) -> None:
    global _LIVE_DATABASE_URL
    config.addinivalue_line(
        "markers",
        "integration: needs Postgres and/or bronze / large fixtures",
    )
    try:
        from undercurrent.common.settings import Settings

        _LIVE_DATABASE_URL = Settings().database_url
        os.environ["_UC_LIVE_DATABASE_URL"] = _LIVE_DATABASE_URL
    except Exception:  # noqa: BLE001 — settings may be unavailable offline
        _LIVE_DATABASE_URL = os.environ.get("DATABASE_URL")


@pytest.fixture(autouse=True)
def _restore_live_db_outside_itest(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Keep contract/e2e/unit on the live DB when mixed with itests under testmon."""
    path = str(getattr(request, "fspath", "") or "").replace("\\", "/")
    if "/tests/integration/" in path:
        yield
        return
    live = os.environ.get("_UC_LIVE_DATABASE_URL") or _LIVE_DATABASE_URL
    if live:
        monkeypatch.setenv("DATABASE_URL", live)
    yield


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Auto-tag by path; attach xdist groups for shared resources."""
    mark_integration = pytest.mark.integration
    mark_shared_db = pytest.mark.xdist_group("shared_db")
    mark_e2e = pytest.mark.xdist_group("e2e")
    for item in items:
        path = str(item.fspath).replace("\\", "/")
        name = path.rsplit("/", 1)[-1]
        if "/tests/integration/" in path:
            item.add_marker(mark_integration)
        if "/tests/contract/" in path:
            # Contract suite hits the live analytics DB (read-mostly).
            item.add_marker(mark_integration)
            item.add_marker(mark_shared_db)
        if "/tests/e2e/" in path:
            item.add_marker(mark_integration)
            item.add_marker(mark_e2e)
        if "/tests/faults/" in path:
            item.add_marker(mark_integration)
        if name in _BRONZE_HEAVY_UNIT and "/tests/unit/" in path:
            item.add_marker(mark_integration)


@pytest.fixture(scope="session")
def worker_id(request: pytest.FixtureRequest) -> str:
    """xdist worker id (`gw0`…) or `master` when not parallel."""
    workerinput = getattr(request.config, "workerinput", None)
    if workerinput is not None:
        return str(workerinput["workerid"])
    return "master"
