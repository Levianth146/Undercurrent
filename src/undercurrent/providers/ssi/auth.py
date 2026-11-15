"""SSI auth with token cache + refresh / OTP approval (lazy ssi_sdk import)."""

from __future__ import annotations

import json
import logging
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


class SdkAuthBackend:
    """Wraps ssi_sdk Auth — imported only when constructed."""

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
        self._auth = Auth(cfg)

    def try_cached(self) -> dict[str, Any] | None:
        cached = self._cache.load()
        if not cached or not cached.get("access_token"):
            return None
        # Treat presence as valid; SDK refresh handles expiry on use.
        return cached

    def refresh(self) -> dict[str, Any]:
        result = self._auth.refresh()
        data = _as_dict(result)
        self._cache.save(data)
        return data

    def request_otp(self, *, timeout_s: float) -> dict[str, Any]:
        # SDK may expose request_otp / get_otp; poll until timeout.
        request = getattr(self._auth, "request_otp", None)
        if request is None:
            raise AuthError("AUTH")
        result = request(timeout=timeout_s)
        data = _as_dict(result)
        if not data.get("access_token"):
            raise AuthError("AUTH")
        self._cache.save(data)
        return data


def _as_dict(result: Any) -> dict[str, Any]:
    if isinstance(result, dict):
        return result
    if hasattr(result, "__dict__"):
        return {k: v for k, v in vars(result).items() if not k.startswith("_")}
    return {"access_token": str(result)}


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
