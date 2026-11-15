"""Pull-universe resolver: bronze event=universe ∪ SSI VN30 ∪ config extras."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from undercurrent.collector.bronze_writer import read_bronze_file


@dataclass
class PullUniverse:
    equities: list[str]
    indexes: list[str]
    origins: dict[str, set[str]] = field(default_factory=dict)
    neo_source: str = "unavailable"  # bronze_universe | unavailable
    diffs: dict[str, list[str]] = field(default_factory=dict)
    neo_unavailable_message: str | None = None


def load_universe_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data if isinstance(data, dict) else {}


def read_neo_universe_from_bronze(bronze_dir: Path) -> list[str] | None:
    """Latest _conn event=universe with a full equities list, or None."""
    if not bronze_dir.is_dir():
        return None
    candidates: list[tuple[str, list[str]]] = []
    for path in sorted(bronze_dir.rglob("_conn-*.jsonl.zst")):
        try:
            rows = read_bronze_file(path)
        except OSError:
            continue
        for row in rows:
            if row.get("topic") != "_conn":
                continue
            payload = row.get("payload_json") or {}
            if not isinstance(payload, dict):
                continue
            if payload.get("event") != "universe":
                continue
            detail = payload.get("detail") or {}
            equities = detail.get("equities")
            if isinstance(equities, list) and equities and all(
                isinstance(x, str) for x in equities
            ):
                recv = str(row.get("recv_ts") or "")
                candidates.append((recv, list(equities)))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0])
    return candidates[-1][1]


def equities_from_ssi_constituents(payload: dict[str, Any]) -> list[str]:
    data = payload.get("data") or payload
    rows = data if isinstance(data, list) else (data.get("content") or data.get("items") or [])
    if not isinstance(rows, list):
        return []
    out: list[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        sym = row.get("symbol") or row.get("Symbol") or row.get("stockSymbol")
        if sym:
            out.append(str(sym))
    return out


def equities_from_ssi_bronze_and_manifest(
    bronze_dir: Path, *, indexes: set[str]
) -> list[str]:
    """Offline universe: symbols covered in SSI bronze / daily manifest (not indexes)."""
    found: set[str] = set()
    manifest_path = bronze_dir / "_manifests" / "ssi_daily.json"
    if manifest_path.is_file():
        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = {}
        if isinstance(raw, dict):
            for sym in raw.get("symbols") or {}:
                if sym not in indexes:
                    found.add(str(sym))
    if bronze_dir.is_dir():
        for path in bronze_dir.rglob("ssi_daily-*.jsonl.zst"):
            try:
                rows = read_bronze_file(path)
            except OSError:
                continue
            for row in rows:
                req_raw = row.get("request")
                req = req_raw if isinstance(req_raw, dict) else {}
                sym = req.get("symbol") or row.get("key")
                if sym and str(sym) not in indexes:
                    found.add(str(sym))
    return sorted(found)


def resolve_pull_universe(
    *,
    bronze_dir: Path,
    universe_config: Path,
    ssi_constituents: dict[str, Any] | None,
) -> PullUniverse:
    cfg = load_universe_yaml(universe_config)
    extras = [str(x) for x in (cfg.get("extra_equities") or [])]
    indexes = [str(x) for x in (cfg.get("indices") or ["VNINDEX", "VN30"])]
    if "VN30" not in indexes:
        indexes.append("VN30")
    if "VNINDEX" not in indexes:
        indexes.append("VNINDEX")

    neo = read_neo_universe_from_bronze(bronze_dir)
    ssi = equities_from_ssi_constituents(ssi_constituents or {})

    origins: dict[str, set[str]] = {}
    for s in neo or []:
        origins.setdefault(s, set()).add("NEO")
    for s in ssi:
        origins.setdefault(s, set()).add("SSI")
    for s in extras:
        origins.setdefault(s, set()).add("CONFIG")

    equities = sorted(origins.keys())
    neo_set = set(neo or [])
    ssi_set = set(ssi)
    cfg_set = set(extras)

    pu = PullUniverse(
        equities=equities,
        indexes=indexes,
        origins=origins,
        neo_source="bronze_universe" if neo else "unavailable",
        diffs={
            "neo_only": sorted(neo_set - ssi_set - cfg_set),
            "ssi_only": sorted(ssi_set - neo_set - cfg_set),
            "config_only": sorted(cfg_set - neo_set - ssi_set),
        },
    )
    if not neo:
        pu.neo_unavailable_message = "NEO universe list unavailable in bronze"
    return pu


def parse_jsonl_zst_loose(path: Path) -> list[dict[str, Any]]:
    """Read bronze file; tolerates missing files."""
    if not path.is_file():
        return []
    return read_bronze_file(path)
