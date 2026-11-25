"""Sentry init + scrubbing (F010). Empty DSN / CI / pytest → disabled."""

from __future__ import annotations

import os
import re
import subprocess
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

_DENY_KEY_RE = re.compile(
    r"|".join(re.escape(k) for k in sorted(DENYLIST, key=len, reverse=True)),
    re.IGNORECASE,
)
# Query/body fragments like token=abc or account=123456
_DENY_ASSIGN_RE = re.compile(
    rf"(?i)\b(?:{'|'.join(re.escape(k) for k in _EXTRA_DENYLIST)})\s*=\s*([^\s&;\"']+)"
)
_BEARER_RE = re.compile(r"(?i)(authorization\s*[:=]\s*)(bearer\s+)?\S+")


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


def sentry_force_disabled() -> bool:
    """Tests / e2e / CI never send — even if a DSN is present in the environment."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return True
    ci = os.environ.get("CI", "").strip().lower()
    if ci in {"1", "true", "yes"}:
        return True
    flag = os.environ.get("SENTRY_DISABLED", "").strip().lower()
    return flag in {"1", "true", "yes"}


def _strip_url_query(url: str) -> str:
    parts = urlsplit(url)
    if not parts.query and not parts.fragment:
        return url
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _scrub_string(value: str) -> str:
    s = _BEARER_RE.sub(r"\1\2<REDACTED>", value)
    s = _DENY_ASSIGN_RE.sub(lambda m: m.group(0).split("=", 1)[0] + "=<REDACTED>", s)
    # Strip query strings embedded in free text
    if "://" in s and "?" in s:
        # Only rewrite URL-shaped substrings
        chunks: list[str] = []
        last = 0
        for m in re.finditer(r"https?://[^\s\"']+", s):
            chunks.append(s[last : m.start()])
            chunks.append(_strip_url_query(m.group(0)))
            last = m.end()
        chunks.append(s[last:])
        s = "".join(chunks)
    return s


def scrub_value(key: str | None, value: Any) -> Any:
    """Recursively redact denylist keys and sensitive string patterns."""
    if key is not None and _DENY_KEY_RE.search(str(key)):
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
    """In-place-safe deep scrub used by before_send / unit tests."""
    scrubbed = scrub_value(None, event)
    assert isinstance(scrubbed, dict)
    # Request URL query
    req = scrubbed.get("request")
    if isinstance(req, dict) and isinstance(req.get("url"), str):
        req["url"] = _strip_url_query(req["url"])
        if "query_string" in req:
            req["query_string"] = "<REDACTED>"
        headers = req.get("headers")
        if isinstance(headers, dict):
            req["headers"] = {
                k: ("<REDACTED>" if _DENY_KEY_RE.search(str(k)) else scrub_value(str(k), v))
                for k, v in headers.items()
            }
    # Breadcrumbs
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
    """409 DUPLICATE_PRETRADE, 4xx validation, risk REJECT — do not report."""
    if not hint:
        return False
    exc_info = hint.get("exc_info")
    if not exc_info or len(exc_info) < 2:
        return False
    exc = exc_info[1]
    # Starlette / FastAPI HTTPException
    status = getattr(exc, "status_code", None)
    detail = getattr(exc, "detail", None)
    if status is not None and 400 <= int(status) < 500:
        return True
    if isinstance(detail, dict) and str(detail.get("error") or "") == "DUPLICATE_PRETRADE":
        return True
    # Pydantic / FastAPI validation
    name = type(exc).__name__
    if name in {"RequestValidationError", "ValidationError", "ResponseValidationError"}:
        return True
    # Risk gate REJECT surfaced as exception message (defensive)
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
        return scrub_event_dict(event)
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


def init_sentry(
    *,
    dsn: str,
    server_name: str,
    environment: str | None = None,
) -> bool:
    """Initialize Sentry. Returns True if enabled."""
    dsn = (dsn or "").strip()
    if not dsn or sentry_force_disabled():
        return False
    env = (environment or os.environ.get("SENTRY_ENVIRONMENT") or "dev").strip()
    if env not in {"dev", "ec2"}:
        env = "dev"
    sentry_sdk.init(
        dsn=dsn,
        environment=env,
        release=git_short_sha(),
        server_name=server_name,
        send_default_pii=False,
        include_local_variables=False,
        event_scrubber=EventScrubber(denylist=DENYLIST, recursive=True),
        before_send=before_send,
        before_breadcrumb=before_breadcrumb,
        traces_sample_rate=0.0,
        profiles_sample_rate=0.0,
        # No Session Replay (server SDK).
    )
    return True


def init_api_sentry(dsn: str, *, environment: str | None = None) -> bool:
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration

    dsn = (dsn or "").strip()
    if not dsn or sentry_force_disabled():
        return False
    env = (environment or os.environ.get("SENTRY_ENVIRONMENT") or "dev").strip()
    if env not in {"dev", "ec2"}:
        env = "dev"
    # Only 5xx count as failed requests — 4xx validation stays local.
    failed_5xx = set(range(500, 600))
    sentry_sdk.init(
        dsn=dsn,
        environment=env,
        release=git_short_sha(),
        server_name="api-dev",
        send_default_pii=False,
        include_local_variables=False,
        event_scrubber=EventScrubber(denylist=DENYLIST, recursive=True),
        before_send=before_send,
        before_breadcrumb=before_breadcrumb,
        traces_sample_rate=0.0,
        profiles_sample_rate=0.0,
        integrations=[
            StarletteIntegration(failed_request_status_codes=failed_5xx),
            FastApiIntegration(failed_request_status_codes=failed_5xx),
        ],
    )
    return True
