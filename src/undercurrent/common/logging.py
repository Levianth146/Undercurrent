"""Structlog setup with secret redaction."""

from __future__ import annotations

import logging
import re
from collections.abc import MutableMapping
from typing import Any

import structlog

_SENSITIVE = re.compile(
    r"(authorization|access_token|refresh_token|password|passwd|secret|"
    r"api[_-]?key|x-api-key|uc_api_key)",
    re.IGNORECASE,
)


def _redact_value(key: str, value: Any) -> Any:
    if _SENSITIVE.search(key):
        return "<REDACTED>"
    if isinstance(value, dict):
        return {k: _redact_value(str(k), v) for k, v in value.items()}
    if isinstance(value, str) and len(value) > 20 and "Bearer " in value:
        return "<REDACTED>"
    return value


def redact_processor(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    for k in list(event_dict.keys()):
        event_dict[k] = _redact_value(str(k), event_dict[k])
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    from undercurrent.common.sentry_setup import structlog_sentry_processor

    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO))
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            redact_processor,
            # After redaction — forwards level>=error to Sentry (PrintLogger sees nothing).
            structlog_sentry_processor,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> Any:
    return structlog.get_logger(name)
