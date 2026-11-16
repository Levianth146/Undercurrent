"""FORMULAS N/A — data-driven NEO Avro decode from configs/neo_avro_schema.yaml."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from undercurrent.common.settings import get_settings
from undercurrent.providers.neo.peek import (
    INDEX_MINUTE,
    MARKET_INFO,
    MARKET_SESSION,
    STOCK_INFO,
    _read_avro_string,
    _read_zigzag,
)

# Tentative marketInfo layout (NEO_FIELDS §2.0) until schema YAML lists it.
_MARKET_INFO_FIELDS: list[tuple[str, dict[int, str]]] = [
    ("dateString", {1: "str"}),
    ("indexValue", {1: "str"}),
    ("indexTime", {1: "str"}),
    ("indexChange", {1: "f32"}),
    ("indexPercentChange", {1: "f32"}),
    ("cumVolume", {1: "long"}),
    ("cumValue", {1: "long"}),
    ("marketStatus", {1: "str"}),
    ("advances", {1: "long"}),
    ("declines", {1: "long"}),
    ("unchanged", {1: "long"}),
    ("indexCode", {1: "str"}),
    ("indexName", {1: "str"}),
]


@dataclass(frozen=True)
class DecodeSuccess:
    topic: str
    fields: dict[str, Any]
    tag: int


@dataclass(frozen=True)
class DecodeFailure:
    error: str
    tag: int | None = None
    field: str | None = None
    branch: int | None = None


@dataclass(frozen=True)
class DecodeUnsupported:
    """Known tag in neo_type_ids but no decoder yet (e.g. indexMinute)."""

    topic: str
    tag: int


DecodeResult = DecodeSuccess | DecodeFailure | DecodeUnsupported


@lru_cache(maxsize=2)
def load_avro_schema(path: str | None = None) -> dict[str, Any]:
    cfg = path or get_settings().neo_avro_schema_config
    data = yaml.safe_load(Path(cfg).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("neo_avro_schema must be a mapping")
    return data


def clear_avro_schema_cache() -> None:
    load_avro_schema.cache_clear()


def _read_f32(buf: bytes, i: int) -> tuple[float, int]:
    if i + 4 > len(buf):
        raise ValueError("truncated_f32")
    return struct.unpack_from("<f", buf, i)[0], i + 4


def _read_f64(buf: bytes, i: int) -> tuple[float, int]:
    if i + 8 > len(buf):
        raise ValueError("truncated_f64")
    return struct.unpack_from("<d", buf, i)[0], i + 8


def _read_typed(buf: bytes, i: int, typ: str) -> tuple[Any, int]:
    if typ == "str":
        return _read_avro_string(buf, i)
    if typ == "f32":
        return _read_f32(buf, i)
    if typ == "f64":
        return _read_f64(buf, i)
    if typ == "long":
        return _read_zigzag(buf, i)
    raise ValueError(f"unknown_wire_type={typ}")


def _read_union_field(
    buf: bytes, i: int, name: str, branches: dict[int, str]
) -> tuple[Any, int]:
    branch, i = _read_zigzag(buf, i)
    if branch == 0:
        return None, i
    typ = branches.get(branch)
    if typ is None:
        raise _Malformed(name, branch)
    val, i = _read_typed(buf, i, typ)
    return val, i


class _Malformed(Exception):
    def __init__(self, field: str, branch: int) -> None:
        self.field = field
        self.branch = branch
        super().__init__(f"unlisted_branch field={field} branch={branch}")


def _decode_stock_info(buf: bytes, schema: dict[str, Any]) -> DecodeResult:
    spec = schema.get("stockInfo")
    if not isinstance(spec, dict):
        return DecodeFailure("missing_stockInfo_schema", STOCK_INFO)
    try:
        i = 1  # skip tag
        fields: dict[str, Any] = {}
        for head in spec.get("head") or []:
            name = head["name"]
            typ = head["type"]
            if typ != "str":
                return DecodeFailure("bad_head_type", STOCK_INFO, name)
            val, i = _read_avro_string(buf, i)
            fields[name] = val
        for field in spec.get("fields") or []:
            name = str(field["name"])
            branches = {int(k): str(v) for k, v in (field.get("branches") or {}).items()}
            try:
                val, i = _read_union_field(buf, i, name, branches)
            except _Malformed as e:
                return DecodeFailure("unlisted_branch", STOCK_INFO, e.field, e.branch)
            fields[name] = val
        return DecodeSuccess("stockInfo", fields, STOCK_INFO)
    except ValueError as e:
        return DecodeFailure(str(e), STOCK_INFO)


def _decode_market_session(buf: bytes, schema: dict[str, Any]) -> DecodeResult:
    spec = schema.get("marketSession")
    if not isinstance(spec, dict):
        return DecodeFailure("missing_marketSession_schema", MARKET_SESSION)
    try:
        i = 1
        fields: dict[str, Any] = {}
        for field in spec.get("fields") or []:
            name = str(field["name"])
            branches = {int(k): str(v) for k, v in (field.get("branches") or {}).items()}
            try:
                val, i = _read_union_field(buf, i, name, branches)
            except _Malformed as e:
                return DecodeFailure("unlisted_branch", MARKET_SESSION, e.field, e.branch)
            fields[name] = val
        return DecodeSuccess("marketSession", fields, MARKET_SESSION)
    except ValueError as e:
        return DecodeFailure(str(e), MARKET_SESSION)


def _decode_market_info(buf: bytes) -> DecodeResult:
    try:
        i = 1
        fields: dict[str, Any] = {}
        for name, branches in _MARKET_INFO_FIELDS:
            try:
                val, i = _read_union_field(buf, i, name, branches)
            except _Malformed as e:
                return DecodeFailure("unlisted_branch", MARKET_INFO, e.field, e.branch)
            fields[name] = val
            if i >= len(buf):
                break
        return DecodeSuccess("marketInfo", fields, MARKET_INFO)
    except ValueError as e:
        return DecodeFailure(str(e), MARKET_INFO)


def decode_frame(payload: bytes, *, schema_path: str | None = None) -> DecodeResult:
    """Decode one NEO binary frame. Unlisted branch / truncate → DecodeFailure."""
    if not payload:
        return DecodeFailure("empty")
    tag = payload[0]
    schema = load_avro_schema(schema_path)
    if tag == STOCK_INFO:
        return _decode_stock_info(payload, schema)
    if tag == MARKET_SESSION:
        return _decode_market_session(payload, schema)
    if tag == MARKET_INFO:
        return _decode_market_info(payload)
    if tag == INDEX_MINUTE:
        return DecodeUnsupported("indexMinute", INDEX_MINUTE)
    return DecodeFailure(f"unknown_tag=0x{tag:02x}", tag)
