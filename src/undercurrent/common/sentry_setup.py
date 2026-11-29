"""Sentry init + scrubbing (F010/F010b). Empty DSN / CI / pytest → disabled."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import MutableMapping
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import sentry_sdk
from sentry_sdk.scrubber import DEFAULT_DENYLIST, EventScrubber

# Extra keys beyond SDK defaults — never leave the process in clear text.
_EXTRA_DENYLIST: tuple[str, ...] = (
    "token",
    "access_token",
    "refresh_token",
    "consumer_id",
    "consumer_secret",
    "private_key",
    "otp",
    "password",
    "account",
    "account_no",
    "pin",
    "authorization",
    "x-api-key",
    "uc_api_key",
    "api_key",
    "api_secret",
)

DENYLIST: list[str] = list(dict.fromkeys([*DEFAULT_DENYLIST, *_EXTRA_DENYLIST]))


def _norm_key(key: str) -> str:
    return key.lower().replace("-", "_")


_DENY_KEYS_NORM: frozenset[str] = frozenset(_norm_key(k) for k in DENYLIST)

# Query/body: token=abc ; JSON/repr: "access_token": "…" / 'password': '…'
_DENY_ASSIGN_RE = re.compile(
    rf"(?i)\b(?:{'|'.join(re.escape(k) for k in _EXTRA_DENYLIST)})\s*=\s*([^\s&;\"']+)"
)
_DENY_JSON_RE = re.compile(
    rf"(?i)([\"'])({'|'.join(re.escape(k) for k in _EXTRA_DENYLIST)})\1\s*:\s*([\"'])(.*?)\3"
)
_BEARER_RE = re.compile(r"(?i)(authorization\s*[:=]\s*)(bearer\s+)?\S+")
_URL_RE = re.compile(r"(?:https?|wss?)://[^\s\"'<>]+", re.IGNORECASE)

# Live secret values registered at init / token refresh (exact substring replace).
_SECRET_VALUES: set[str] = set()

# API-only: drop expected 4xx / DUPLICATE_PRETRADE / risk REJECT.
_DROP_DOMAIN_ERRORS: bool = False
_SENTRY_ENABLED: bool = False


def register_secret(value: str | None) -> None:
    """Add a live secret for value-based redaction (tokens, accounts, keys)."""
    if value is None:
        return
    s = str(value).strip()
    if len(s) < 3:
        return
    _SECRET_VALUES.add(s)


def clear_secret_registry() -> None:
    """Test helper — empty the live-secret registry."""
    _SECRET_VALUES.clear()


def register_secrets_from_settings(settings: Any) -> None:
    """Seed registry from Settings / env-backed credentials."""
    for attr in (
        "neo_username",
        "neo_password",
        "neo_device_id",
        "ssi_client_id",
        "ssi_api_key",
        "ssi_api_secret",
        "ssi_private_key",
        "uc_api_key",
    ):
        register_secret(getattr(settings, attr, None))


def git_short_sha() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        )
        sha = out.strip()
        return sha or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def resolve_release(settings: Any | None = None) -> str:
    """Settings.sentry_release → git short SHA → ``unknown`` (EC2 has no .git)."""
    if settings is not None:
        from_settings = str(getattr(settings, "sentry_release", "") or "").strip()
        if from_settings:
            return from_settings
    env = os.environ.get("SENTRY_RELEASE", "").strip()
    if env:
        return env
    sha = git_short_sha()
    return sha if sha and sha != "unknown" else "unknown"


def sentry_force_disabled() -> bool:
    """Tests / e2e / CI never send — even if a DSN is present in the environment."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return True
    ci = os.environ.get("CI", "").strip().lower()
    if ci in {"1", "true", "yes"}:
        return True
    flag = os.environ.get("SENTRY_DISABLED", "").strip().lower()
    return flag in {"1", "true", "yes"}


def sentry_enabled() -> bool:
    return _SENTRY_ENABLED and not sentry_force_disabled()


def _key_denied(key: str | None) -> bool:
    if key is None:
        return False
    return _norm_key(str(key)) in _DENY_KEYS_NORM


def _strip_url_query(url: str) -> str:
    parts = urlsplit(url)
    if not parts.query and not parts.fragment:
        return url
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _scrub_secret_substrings(s: str) -> str:
    for secret in sorted(_SECRET_VALUES, key=len, reverse=True):
        if secret and secret in s:
            s = s.replace(secret, "<REDACTED>")
    return s


def _scrub_string(value: str) -> str:
    s = _scrub_secret_substrings(value)
    s = _BEARER_RE.sub(r"\1\2<REDACTED>", s)
    s = _DENY_ASSIGN_RE.sub(lambda m: m.group(0).split("=", 1)[0] + "=<REDACTED>", s)
    s = _DENY_JSON_RE.sub(r"\1\2\1: \3<REDACTED>\3", s)
    # Strip query strings in http(s)/ws(s) URL-shaped substrings
    if "://" in s and "?" in s:
        chunks: list[str] = []
        last = 0
        for m in _URL_RE.finditer(s):
            chunks.append(s[last : m.start()])
            chunks.append(_strip_url_query(m.group(0)))
            last = m.end()
        chunks.append(s[last:])
        s = "".join(chunks)
    return s


def scrub_value(key: str | None, value: Any) -> Any:
    """Recursively redact denylist keys (exact normalized match) and patterns."""
    if _key_denied(key):
        return "<REDACTED>"
    if isinstance(value, dict):
        return {k: scrub_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub_value(key, v) for v in value]
    if isinstance(value, tuple):
        return tuple(scrub_value(key, v) for v in value)
    if isinstance(value, str):
        return _scrub_string(value)
    return value


def scrub_event_dict(event: dict[str, Any]) -> dict[str, Any]:
    """Deep scrub used by before_send / unit tests."""
    scrubbed = scrub_value(None, event)
    assert isinstance(scrubbed, dict)
    req = scrubbed.get("request")
    if isinstance(req, dict) and isinstance(req.get("url"), str):
        req["url"] = _strip_url_query(req["url"])
        if "query_string" in req:
            req["query_string"] = "<REDACTED>"
        headers = req.get("headers")
        if isinstance(headers, dict):
            req["headers"] = {
                k: ("<REDACTED>" if _key_denied(k) else scrub_value(str(k), v))
                for k, v in headers.items()
            }
    crumbs = scrubbed.get("breadcrumbs")
    if isinstance(crumbs, dict):
        values = crumbs.get("values")
        if isinstance(values, list):
            for c in values:
                if not isinstance(c, dict):
                    continue
                data = c.get("data")
                if isinstance(data, dict):
                    if isinstance(data.get("url"), str):
                        data["url"] = _strip_url_query(data["url"])
                    c["data"] = scrub_value(None, data)
                if isinstance(c.get("message"), str):
                    c["message"] = _scrub_string(c["message"])
    return scrubbed


def _is_expected_domain_error(hint: dict[str, Any] | None) -> bool:
    """API-only: 409 DUPLICATE_PRETRADE, 4xx validation, risk REJECT."""
    if not _DROP_DOMAIN_ERRORS or not hint:
        return False
    exc_info = hint.get("exc_info")
    if not exc_info or len(exc_info) < 2:
        return False
    exc = exc_info[1]
    status = getattr(exc, "status_code", None)
    detail = getattr(exc, "detail", None)
    if status is not None and 400 <= int(status) < 500:
        return True
    if isinstance(detail, dict) and str(detail.get("error") or "") == "DUPLICATE_PRETRADE":
        return True
    # Deliberate load shedding by the public compute queue, not a failure.
    if isinstance(detail, dict) and str(detail.get("error") or "") == "COMPUTE_BUSY":
        return True
    name = type(exc).__name__
    if name in {"RequestValidationError", "ValidationError", "ResponseValidationError"}:
        return True
    msg = str(exc)
    if "DUPLICATE_PRETRADE" in msg:
        return True
    if re.search(r"\bREJECT\b", msg) and "gate" in msg.lower():
        return True
    return False


def before_send(event: Any, hint: dict[str, Any]) -> Any | None:
    if _is_expected_domain_error(hint):
        return None
    if isinstance(event, dict):
        scrubbed = scrub_event_dict(event)
        # Do not let Sentry infer geo from client IP.
        scrubbed["user"] = {"ip_address": None}
        return scrubbed
    return event


def before_breadcrumb(crumb: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
    del hint
    data = crumb.get("data")
    if isinstance(data, dict):
        if isinstance(data.get("url"), str):
            data["url"] = _strip_url_query(data["url"])
        crumb["data"] = scrub_value(None, data)
    if isinstance(crumb.get("message"), str):
        crumb["message"] = _scrub_string(crumb["message"])
    return crumb


def capture_ops_failure(
    message: str,
    *,
    exc: BaseException | None = None,
    fingerprint: list[str] | None = None,
    **extra: Any,
) -> None:
    """Explicit ops capture (login / stream-stale / cycle stage). No-op if disabled."""
    if not sentry_enabled():
        return
    with sentry_sdk.push_scope() as scope:
        if fingerprint:
            scope.fingerprint = fingerprint
        for k, v in extra.items():
            scope.set_extra(k, v)
        if exc is not None:
            sentry_sdk.capture_exception(exc)
        else:
            sentry_sdk.capture_message(message, level="error")


def structlog_sentry_processor(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Forward level>=error to Sentry AFTER redaction. PrintLogger still emits."""
    del logger, method_name
    if not sentry_enabled():
        return event_dict
    level = str(event_dict.get("level") or "").lower()
    if level not in {"error", "exception", "critical"}:
        return event_dict
    exc_info = event_dict.get("exc_info")
    with sentry_sdk.push_scope() as scope:
        for k, v in event_dict.items():
            if k in {"event", "level", "timestamp", "exc_info"}:
                continue
            scope.set_extra(str(k), v)
        if exc_info:
            if exc_info is True:
                sentry_sdk.capture_exception(sys.exc_info())
            elif isinstance(exc_info, tuple) and len(exc_info) == 3:
                sentry_sdk.capture_exception(exc_info)
            elif isinstance(exc_info, BaseException):
                sentry_sdk.capture_exception(exc_info)
            else:
                sentry_sdk.capture_message(
                    str(event_dict.get("event") or "error"), level="error"
                )
        else:
            sentry_sdk.capture_message(
                str(event_dict.get("event") or "error"), level="error"
            )
    return event_dict


def _common_init_kwargs(
    *, dsn: str, environment: str, server_name: str, settings: Any | None = None
) -> dict[str, Any]:
    return {
        "dsn": dsn,
        "environment": environment,
        "release": resolve_release(settings),
        "server_name": server_name,
        "send_default_pii": False,
        "include_local_variables": False,
        "event_scrubber": EventScrubber(denylist=DENYLIST, recursive=True),
        "before_send": before_send,
        "before_breadcrumb": before_breadcrumb,
        "traces_sample_rate": 0.0,
        "profiles_sample_rate": 0.0,
    }


def _resolve_env(environment: str | None) -> str:
    env = (environment or os.environ.get("SENTRY_ENVIRONMENT") or "dev").strip()
    return env if env in {"dev", "ec2"} else "dev"


def init_sentry(
    *,
    dsn: str,
    server_name: str,
    environment: str | None = None,
    settings: Any | None = None,
) -> bool:
    """Initialize Sentry for collector / cycle (domain 4xx NOT dropped)."""
    global _DROP_DOMAIN_ERRORS, _SENTRY_ENABLED
    dsn = (dsn or "").strip()
    if not dsn or sentry_force_disabled():
        _SENTRY_ENABLED = False
        _DROP_DOMAIN_ERRORS = False
        return False
    env = _resolve_env(environment)
    _DROP_DOMAIN_ERRORS = False
    if settings is not None:
        register_secrets_from_settings(settings)
    sentry_sdk.init(
        **_common_init_kwargs(
            dsn=dsn, environment=env, server_name=server_name, settings=settings
        )
    )
    _SENTRY_ENABLED = True
    return True


def init_api_sentry(
    dsn: str, *, environment: str | None = None, settings: Any | None = None
) -> bool:
    """Initialize Sentry for FastAPI (drops expected 4xx / DUPLICATE_PRETRADE)."""
    global _DROP_DOMAIN_ERRORS, _SENTRY_ENABLED
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration

    dsn = (dsn or "").strip()
    if not dsn or sentry_force_disabled():
        _SENTRY_ENABLED = False
        _DROP_DOMAIN_ERRORS = False
        return False
    env = _resolve_env(environment)
    _DROP_DOMAIN_ERRORS = True
    if settings is not None:
        register_secrets_from_settings(settings)
    failed_5xx = set(range(500, 600))
    kwargs = _common_init_kwargs(
        dsn=dsn, environment=env, server_name="api-dev", settings=settings
    )
    kwargs["integrations"] = [
        StarletteIntegration(failed_request_status_codes=failed_5xx),
        FastApiIntegration(failed_request_status_codes=failed_5xx),
    ]
    sentry_sdk.init(**kwargs)
    _SENTRY_ENABLED = True
    return True
