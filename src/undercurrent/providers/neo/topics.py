"""NEO bronze topic names from ``configs/neo_type_ids.yaml`` + legacy aliases.

Record ``topic`` / filename prefix changed from legacy tags (``type-2``) to
canonical Avro names (``stockInfo``) on 2026-11-17. Callers must resolve via
this module — never hardcode either string.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

# Legacy bronze topic / filename prefixes → canonical neo_type_ids name
LEGACY_BRONZE_TOPIC_ALIASES: dict[str, tuple[str, ...]] = {
    "stockInfo": ("type-2",),
    "marketInfo": ("type-1",),
    "marketSession": ("type5",),
}


def load_type_id_map(path: str | Path = "configs/neo_type_ids.yaml") -> dict[int, str]:
    p = Path(path)
    if not p.exists():
        return {}
    raw: Any = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return {int(k): str(v) for k, v in raw.items()}


def bronze_topics_for(
    canonical: str,
    *,
    type_ids_path: str | Path = "configs/neo_type_ids.yaml",
) -> frozenset[str]:
    """All bronze ``topic`` values that mean ``canonical`` (yaml name + aliases)."""
    type_ids = load_type_id_map(type_ids_path)
    known = set(type_ids.values())
    if canonical not in known and canonical not in LEGACY_BRONZE_TOPIC_ALIASES:
        msg = f"unknown canonical topic {canonical!r}; not in {type_ids_path}"
        raise ValueError(msg)
    aliases = LEGACY_BRONZE_TOPIC_ALIASES.get(canonical, ())
    return frozenset({canonical, *aliases})


def stock_info_bronze_topics(
    *,
    type_ids_path: str | Path = "configs/neo_type_ids.yaml",
) -> frozenset[str]:
    """Topics for equity/futures stock snapshots (``stockInfo`` / legacy ``type-2``)."""
    type_ids = load_type_id_map(type_ids_path)
    # Prefer the yaml value for tag 0x03 when present
    canonical = type_ids.get(0x03, "stockInfo")
    return bronze_topics_for(canonical, type_ids_path=type_ids_path)
