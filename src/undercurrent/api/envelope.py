"""Shared JSON envelope for F008 responses. FORMULAS/disclaimer — constitution VII."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from zoneinfo import ZoneInfo

Quality = Literal["OK", "DEGRADED", "STALE", "NO_DATA"]
Mode = Literal["LIVE", "REPLAY"]

DISCLAIMER = "Công cụ phân tích học thuật, không phải khuyến nghị đầu tư."
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def format_hcm(ts: datetime | None) -> str | None:
    """ISO-8601 with explicit +07:00. ``None`` stays ``None`` (never wall-clock now)."""
    if ts is None:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=_HCM)
    return ts.astimezone(_HCM).isoformat(timespec="seconds")


def decimal_str(value: Decimal | float | int | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        return format(Decimal(str(value)), "f")
    return str(value)


def wrap(
    data: Any,
    *,
    data_as_of: datetime | str | None,
    mode: Mode,
    source: str,
    quality: Quality,
    run_id: str | None = None,
    engine_config_hash: str | None = None,
    pretrade_config_hash: str | None = None,
    stage_hint: dict[str, Any] | None = None,
    next_cursor: str | None = None,
    config_hash_alias: bool = True,
    dq_flags: list[str] | None = None,
) -> dict[str, Any]:
    """Build the standard response body."""
    if isinstance(data_as_of, datetime) or data_as_of is None:
        as_of = format_hcm(data_as_of)
    else:
        as_of = data_as_of
    body: dict[str, Any] = {
        "data_as_of": as_of,  # null when no data time is known — never now()
        "mode": mode,
        "source": source,
        "quality": quality,
        "disclaimer": DISCLAIMER,
        "data": data,
    }
    if run_id is not None:
        body["run_id"] = run_id
    if engine_config_hash is not None:
        body["engine_config_hash"] = engine_config_hash
        if config_hash_alias:
            body["config_hash"] = engine_config_hash
    if pretrade_config_hash is not None:
        body["pretrade_config_hash"] = pretrade_config_hash
    if stage_hint is not None:
        body["stage_hint"] = stage_hint
    if next_cursor is not None:
        body["next_cursor"] = next_cursor
    if dq_flags:
        body["dq_flags"] = list(dq_flags)
    return body
