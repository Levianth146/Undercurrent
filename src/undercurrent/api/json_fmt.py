"""Normalize API JSON values: jsonb objects, +07 timestamps, decimal money, rounded ratios."""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.execution.format_out import fmt_bps, fmt_pct, fmt_price, fmt_vnd

_HCM = ZoneInfo("Asia/Ho_Chi_Minh")

_MONEY_KEYS = frozenset(
    {
        "cash_vnd",
        "val",
        "f_buy_val",
        "f_sell_val",
        "fee_vnd",
        "nav",
        "reserve_cash_vnd",
        "pulled_vnd",
        "wall_vnd_t0",
        "net_cancelled_vnd",
    }
)
_PRICE_KEYS = frozenset(
    {
        "last_px",
        "mid_px",
        "limit_px",
        "avg_px",
        "price",
        "px",
        "VWAP_vis",
        "open_px",
        "high_px",
        "low_px",
        "close_px",
    }
)
_BPS_KEYS = frozenset(
    {
        "value",
        "z_a",
        "abs_z",
        "s_pos",
        "s_neg",
        "s_display",
        "obi_twa",
        "cost_vis_bps",
        "spread_ticks_twa",
    }
)
_PCT_KEYS = frozenset({"pct_vis"})
_JSON_OBJECT_KEYS = frozenset(
    {"details", "explanation", "pretrade", "tca", "meta", "after_state", "before_state"}
)
_TS_KEYS = frozenset(
    {
        "ts",
        "bar_end",
        "decision_ts",
        "arrival_ts",
        "ended_at",
        "started_at",
        "finished_at",
        "detected_at",
        "data_ts",
    }
)
# NEO KRX futures codes → display labels (PLAN / NEO_FIELDS)
_FUTURES_DISPLAY = {
    "41I1GB000": "VN30F1M",
    "41I1GC000": "VN30F2M",
}


def as_hcm_iso(ts: datetime | str | None) -> str | None:
    if ts is None:
        return None
    if isinstance(ts, str):
        try:
            parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            return ts
        ts = parsed
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=_HCM)
    return ts.astimezone(_HCM).isoformat(timespec="seconds")


def ensure_object(raw: Any) -> Any:
    """Decode JSON-encoded strings; leave dict/list as objects."""
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode()
    if isinstance(raw, str):
        s = raw.strip()
        if s[:1] in "{[":
            try:
                return json.loads(s)
            except json.JSONDecodeError:
                return raw
        return raw
    return raw


def normalize_tree(obj: Any, *, key: str | None = None) -> Any:
    """Recursively normalize a response payload."""
    if key in _JSON_OBJECT_KEYS:
        obj = ensure_object(obj)
    if isinstance(obj, dict):
        return {k: normalize_tree(v, key=k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [normalize_tree(x) for x in obj]
    if key is None:
        return ensure_object(obj)
    if obj is None:
        return None
    if key in _TS_KEYS or key.endswith("_ts") or key.endswith("_at"):
        if isinstance(obj, (datetime, str)):
            return as_hcm_iso(obj)
    if key in _MONEY_KEYS:
        return fmt_vnd(obj)
    if key in _PRICE_KEYS:
        try:
            return fmt_price(Decimal(str(obj)))
        except Exception:  # noqa: BLE001
            return str(obj)
    if key in _PCT_KEYS or key.endswith("_pct"):
        return fmt_pct(float(obj))
    if key in _BPS_KEYS or key.endswith("_bps"):
        return fmt_bps(float(obj))
    if key == "symbol" and isinstance(obj, str):
        return _FUTURES_DISPLAY.get(obj.upper(), obj)
    if isinstance(obj, datetime):
        return as_hcm_iso(obj)
    if isinstance(obj, date) and not isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return format(obj, "f")
    return obj
