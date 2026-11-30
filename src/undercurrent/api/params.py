"""Validated request values: a bad one is a 422 with a vi/en message, never a 500.

Routes declare these types, so a value is refused before any handler or query runs.
``refuse_bad_request`` gives every validation error the same body. It names the
parameters and never repeats their values.
"""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from pydantic import AfterValidator, Field
from starlette.responses import JSONResponse

_SLOT_RE = re.compile(r"([01]?[0-9]|2[0-3]):[0-5][0-9]")
# Far outside the data, and far from the ends of datetime where time zone maths overflows.
_YEARS = range(2000, 2101)
_MAX_VND = Decimal(10**15)
_MAX_QTY = 10**12
_MAX_ID = 2**63 - 1


def _check(ok: bool) -> None:
    if not ok:
        raise ValueError("invalid value")


def _text(value: str) -> str:
    _check("\x00" not in value)  # PostgreSQL text cannot hold NUL
    return value


def _slot(value: str) -> str:
    _check(_SLOT_RE.fullmatch(value) is not None)
    return value


def _timestamp(value: str) -> str:
    _check(datetime.fromisoformat(value).year in _YEARS)
    return value


def _positive_decimal(value: str) -> str:
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("invalid value") from exc
    _check(number.is_finite() and 0 < number <= _MAX_VND)
    return value


def _side(value: str) -> str:
    _check(value.upper() in {"BUY", "SELL"})
    return value


def _date_cursor(value: str) -> str:
    _check(not value or date.fromisoformat(value).year in _YEARS)
    return value


def _opaque_cursor(**fields: Callable[[Any], object]) -> Callable[[str], str]:
    """A base64 JSON cursor, as ``store.queries.encode_cursor`` writes it."""

    def validate(value: str) -> str:
        if value:
            payload = json.loads(base64.urlsafe_b64decode(value.encode()).decode())
            _check(isinstance(payload, dict) and set(payload) == set(fields))
            for name, parse in fields.items():
                parse(payload[name])
        return value

    return validate


def _cursor_id(value: object) -> None:
    _check(type(value) is int and 0 <= value <= _MAX_ID)


def _cursor_ts(value: object) -> None:
    _check(isinstance(value, str))
    _timestamp(str(value))


Text = Annotated[str, AfterValidator(_text)]
Slot = Annotated[str, AfterValidator(_slot)]
AsOf = Annotated[str, AfterValidator(_timestamp)]
Side = Annotated[str, AfterValidator(_side)]
PositiveDecimal = Annotated[str, AfterValidator(_positive_decimal)]
Quantity = Annotated[int, Field(gt=0, le=_MAX_QTY)]
# FORMULAS §C4: participation rate, a share of expected volume.
Rho = Annotated[float, Field(gt=0, le=1, allow_inf_nan=False)]
SessionCursor = Annotated[str, AfterValidator(_date_cursor)]
OrderCursor = Annotated[str, AfterValidator(_opaque_cursor(order_id=_cursor_id))]
FillCursor = Annotated[str, AfterValidator(_opaque_cursor(ts=_cursor_ts, fill_id=_cursor_id))]
BarCursor = Annotated[str, AfterValidator(_opaque_cursor(bar_end=_cursor_ts))]
# A file stem under reports/tca; it is used in a glob pattern.
RUN_ID_PATTERN = r"^[A-Za-z0-9._-]{1,200}$"


def reject_nul(request: Request) -> None:
    """No path or query value may hold NUL, whatever type its route declares."""
    values = [*request.path_params.items(), *request.query_params.multi_items()]
    bad = [(name, value) for name, value in values if "\x00" in str(value)]
    if bad:
        raise RequestValidationError(
            [{"loc": ("query", name), "type": "value_error"} for name, _ in bad]
        )


async def refuse_bad_request(request: Request, exc: Exception) -> JSONResponse:
    """422 for any ``RequestValidationError``, naming the parameters only."""
    assert isinstance(exc, RequestValidationError)
    names: list[str] = []
    for error in exc.errors():
        loc = [part for part in error.get("loc", ()) if isinstance(part, str)]
        name = loc[-1] if loc else "body"
        if name not in names:
            names.append(name)
    listed = ", ".join(names) or "body"
    detail = {
        "error": "BAD_PARAM",
        "params": names,
        "message_vi": f"Tham số không hợp lệ: {listed}.",
        "message_en": f"Invalid parameter: {listed}.",
    }
    return JSONResponse({"detail": detail}, status_code=422)
