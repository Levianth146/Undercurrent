"""Normalize ssi-sdk results (dataclasses/enums) to plain JSON-friendly dicts."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from enum import Enum
from typing import Any


def to_plain(obj: Any) -> Any:
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, dict):
        return {str(k): to_plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_plain(x) for x in obj]
    to_dict = getattr(obj, "to_dict", None)
    if callable(to_dict):
        return to_plain(to_dict())
    if is_dataclass(obj) and not isinstance(obj, type):
        return to_plain(asdict(obj))
    if hasattr(obj, "__dict__"):
        return to_plain({k: v for k, v in vars(obj).items() if not k.startswith("_")})
    return str(obj)


def normalize_market_payload(raw: Any) -> dict[str, Any]:
    """Wrap SDK list/object responses as {\"data\": [plain dict rows]}."""
    plain = to_plain(raw)
    if isinstance(plain, dict):
        if "data" in plain and isinstance(plain["data"], list):
            return {"data": [r for r in plain["data"] if isinstance(r, dict)]}
        # single row
        return {"data": [plain]}
    if isinstance(plain, list):
        rows = []
        for item in plain:
            if isinstance(item, dict):
                rows.append(item)
            else:
                rows.append({"value": item})
        return {"data": rows}
    return {"data": []}
