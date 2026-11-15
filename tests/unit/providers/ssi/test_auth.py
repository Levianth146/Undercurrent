from __future__ import annotations

import pytest
from tests.fixtures.ssi.fake_client import FakeAuthBackend, _camel_token

from undercurrent.common.settings import Settings
from undercurrent.providers.ssi.auth import AuthError, SsiAuth


def test_cached_token_camel_case() -> None:
    settings = Settings()
    auth = SsiAuth(
        settings,
        backend=FakeAuthBackend(cached=_camel_token("cached")),
    )
    assert auth.ensure_session().access_token == "cached"


def test_refresh_ok_camel_case_skips_otp() -> None:
    """Regression: refresh Token.to_dict() is camelCase — must not fall through to OTP."""
    settings = Settings()
    backend = FakeAuthBackend(cached=None, refresh_ok=True)
    auth = SsiAuth(settings, backend=backend)
    sess = auth.ensure_session()
    assert sess.access_token == "refreshed-token"
    assert "accessToken" in sess.raw
    assert backend.refresh_calls == 1
    assert backend.otp_calls == 0


def test_refresh_expired_then_otp() -> None:
    settings = Settings()
    backend = FakeAuthBackend(cached=None, refresh_ok=False, otp_ok=True)
    auth = SsiAuth(settings, backend=backend)
    assert auth.ensure_session().access_token == "otp-token"
    assert backend.otp_calls == 1


def test_approval_timeout_auth() -> None:
    settings = Settings()
    auth = SsiAuth(
        settings,
        backend=FakeAuthBackend(cached=None, refresh_ok=False, otp_ok=False),
    )
    with pytest.raises(AuthError) as ei:
        auth.ensure_session()
    assert ei.value.reason == "AUTH"


def test_valid_cache_skips_refresh_and_otp() -> None:
    settings = Settings()
    backend = FakeAuthBackend(cached=_camel_token("cached"), refresh_ok=True)
    auth = SsiAuth(settings, backend=backend)
    assert auth.ensure_session().access_token == "cached"
    assert backend.refresh_calls == 0
    assert backend.otp_calls == 0
