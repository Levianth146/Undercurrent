from __future__ import annotations

import pytest
from tests.fixtures.ssi.fake_client import FakeAuthBackend

from undercurrent.common.settings import Settings
from undercurrent.providers.ssi.auth import AuthError, SsiAuth


def test_cached_token() -> None:
    settings = Settings()
    auth = SsiAuth(
        settings,
        backend=FakeAuthBackend(cached={"access_token": "cached"}),
    )
    assert auth.ensure_session().access_token == "cached"


def test_refresh_ok() -> None:
    settings = Settings()
    auth = SsiAuth(settings, backend=FakeAuthBackend(cached=None, refresh_ok=True))
    assert auth.ensure_session().access_token == "refreshed-token"


def test_refresh_expired_then_otp() -> None:
    settings = Settings()
    auth = SsiAuth(
        settings,
        backend=FakeAuthBackend(cached=None, refresh_ok=False, otp_ok=True),
    )
    assert auth.ensure_session().access_token == "otp-token"


def test_approval_timeout_auth() -> None:
    settings = Settings()
    auth = SsiAuth(
        settings,
        backend=FakeAuthBackend(cached=None, refresh_ok=False, otp_ok=False),
    )
    with pytest.raises(AuthError) as ei:
        auth.ensure_session()
    assert ei.value.reason == "AUTH"
