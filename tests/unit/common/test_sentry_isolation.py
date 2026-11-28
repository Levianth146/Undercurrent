"""The suite never initializes Sentry with a real DSN and never opens a transport."""

from __future__ import annotations

import os

import pytest
import sentry_sdk

from undercurrent.common.sentry_setup import init_api_sentry, init_sentry
from undercurrent.common.settings import Settings

_DSN_FIELDS = ("sentry_dsn_api", "sentry_dsn_cycle", "sentry_dsn_collector")


def test_every_dsn_setting_is_empty_even_with_an_env_file() -> None:
    settings = Settings()
    declared = {n for n in type(settings).model_fields if n.startswith("sentry_dsn")}
    assert declared == set(_DSN_FIELDS)  # a new DSN setting must be blanked too
    for name in _DSN_FIELDS:
        is_set = bool(getattr(settings, name))  # never put a DSN in an assert message
        assert not is_set, f"{name} is not empty during tests"
        assert os.environ.get(name.upper()) == "", f"{name.upper()} is not forced empty"
    for name in ("SENTRY_DSN", "VITE_SENTRY_DSN_WEB"):
        assert os.environ.get(name) == "", f"{name} is not forced empty"


def test_importing_the_api_leaves_no_client() -> None:
    from undercurrent.api.main import create_app

    create_app()
    assert not sentry_sdk.get_client().is_active()


def test_init_is_a_noop_without_the_pytest_marker(monkeypatch: pytest.MonkeyPatch) -> None:
    """Collection and subprocesses lack PYTEST_CURRENT_TEST: only the empty DSN protects."""
    for name in ("PYTEST_CURRENT_TEST", "CI", "SENTRY_DISABLED"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings()
    assert not init_api_sentry(settings.sentry_dsn_api)
    assert not init_sentry(dsn=settings.sentry_dsn_cycle, server_name="t")
    assert not init_sentry(dsn=settings.sentry_dsn_collector, server_name="t")
    assert not sentry_sdk.get_client().is_active()


def test_a_network_transport_cannot_be_built() -> None:
    with pytest.raises(RuntimeError, match="network transport"):
        sentry_sdk.init(dsn="https://public@localhost/1", default_integrations=False)
    assert not sentry_sdk.get_client().is_active()
