"""SSI auth with token cache + refresh / OTP approval (lazy ssi_sdk import)."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from undercurrent.common.settings import Settings

log = logging.getLogger(__name__)


class AuthError(Exception):
    """Non-renewable or failed authentication."""

    def __init__(self, reason: str = "AUTH") -> None:
        super().__init__(reason)
        self.reason = reason


class AuthBackend(Protocol):
    def try_cached(self) -> dict[str, Any] | None: ...

    def refresh(self) -> dict[str, Any]: ...

    def request_otp(self, *, timeout_s: float) -> dict[str, Any]: ...


@dataclass
class SsiSession:
    access_token: str
    raw: dict[str, Any]


class FileTokenCache:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> dict[str, Any] | None:
        if not self.path.is_file():
            return None
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data), encoding="utf-8")
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            log.info("ssi_token_cache_chmod_skipped")


def map_sdk_auth_error(exc: BaseException) -> AuthError | None:
    """Map ssi-sdk auth failures to AuthError for the reauth path."""
    name = type(exc).__name__
    msg = str(exc)
    low = msg.lower()
    if (
        name == "AuthenticationError"
        or "[401]" in msg
        or "token expired" in low
        or "unauthorized" in low
    ):
        return AuthError("AUTH")
    return None


def _token_dict(token: Any) -> dict[str, Any]:
    if isinstance(token, dict):
        return token
    to_dict = getattr(token, "to_dict", None)
    if callable(to_dict):
        data = to_dict()
        if isinstance(data, dict):
            return data
    raise AuthError("AUTH")


class SdkAuthBackend:
    """Wraps ssi-sdk 3 Auth — imported only when constructed."""

    def __init__(self, settings: Settings, cache: FileTokenCache) -> None:
        try:
            from ssi_sdk import Auth
            from ssi_sdk.config import Config
        except ImportError as exc:
            raise AuthError("USAGE") from exc
        self._cache = cache
        cfg = Config(
            client_id=settings.ssi_client_id,
            api_key=settings.ssi_api_key,
            api_secret=settings.ssi_api_secret,
            private_key=settings.ssi_private_key,
        )
        self.auth = Auth(cfg)

    def try_cached(self) -> dict[str, Any] | None:
        cached = self._cache.load()
        if not cached:
            return None
        try:
            from ssi_sdk.models.auth import Token
        except ImportError as exc:
            raise AuthError("USAGE") from exc
        try:
            token = Token.from_dict(cached)
            self.auth.token_manager.set_token(token)
            if self.auth.is_token_expired:
                log.info("ssi_auth_cache_expired")
                return None
            return _token_dict(token)
        except Exception as exc:
            mapped = map_sdk_auth_error(exc)
            if mapped:
                return None
            log.info("ssi_auth_cache_invalid")
            return None

    def refresh(self) -> dict[str, Any]:
        try:
            token = self.auth.refresh()
            data = _token_dict(token)
            self._cache.save(data)
            return data
        except Exception as exc:
            mapped = map_sdk_auth_error(exc)
            if mapped:
                raise mapped from exc
            raise

    def request_otp(self, *, timeout_s: float) -> dict[str, Any]:
        """Push approval via request_otp + ensure_authenticated (no interactive OTP)."""
        try:
            res = self.auth.request_otp()
        except Exception as exc:
            mapped = map_sdk_auth_error(exc)
            raise (mapped or AuthError("AUTH")) from exc
        payload = res if isinstance(res, dict) else {}
        inner = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        if not isinstance(inner, dict):
            raise AuthError("AUTH")
        tx = inner.get("transactionId") or inner.get("transaction_id")
        if not tx:
            raise AuthError("AUTH")
        _ = timeout_s  # AuthBackend protocol; SDK poll fixed at 12×5s
        try:
            self.auth.ensure_authenticated(
                transaction_id=str(tx),
                poll_interval_ms=5000,
                poll_max_retries=12,
            )
        except Exception as exc:
            mapped = map_sdk_auth_error(exc)
            raise (mapped or AuthError("AUTH")) from exc
        token = getattr(self.auth, "token", None)
        if token is None:
            raise AuthError("AUTH")
        data = _token_dict(token)
        self._cache.save(data)
        return data


class SsiAuth:
    """Order: cached token → refresh → OTP/push approval (≤60 s)."""

    def __init__(
        self,
        settings: Settings,
        *,
        backend: AuthBackend | None = None,
        otp_timeout_s: float = 60.0,
    ) -> None:
        self.settings = settings
        self.otp_timeout_s = otp_timeout_s
        cache_path = Path(settings.ssi_token_cache).expanduser()
        self._cache = FileTokenCache(cache_path)
        if backend is not None:
            self._backend = backend
        else:
            self._backend = SdkAuthBackend(settings, self._cache)

    @property
    def sdk_auth(self) -> Any:
        if isinstance(self._backend, SdkAuthBackend):
            return self._backend.auth
        raise AuthError("USAGE")

    def ensure_session(self) -> SsiSession:
        cached = self._backend.try_cached()
        if cached and cached.get("access_token"):
            log.info("ssi_auth_cache_hit")
            return SsiSession(access_token=str(cached["access_token"]), raw=cached)
        try:
            data = self._backend.refresh()
            tok = data.get("access_token")
            if tok:
                log.info("ssi_auth_refresh_ok")
                return SsiSession(access_token=str(tok), raw=data)
        except AuthError:
            raise
        except Exception:
            log.info("ssi_auth_refresh_failed")
        try:
            data = self._backend.request_otp(timeout_s=self.otp_timeout_s)
        except AuthError:
            raise
        except Exception as exc:
            raise AuthError("AUTH") from exc
        tok = data.get("access_token")
        if not tok:
            raise AuthError("AUTH")
        log.info("ssi_auth_otp_ok")
        return SsiSession(access_token=str(tok), raw=data)
