"""Load configs/market_rules.yaml once."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from undercurrent.common.settings import get_settings


@lru_cache(maxsize=4)
def load_market_rules(path: str | None = None) -> dict[str, Any]:
    cfg = path or get_settings().market_rules_config
    raw = Path(cfg).read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    if not isinstance(data, dict):
        raise ValueError(f"market_rules must be a mapping: {cfg}")
    return data


def clear_market_rules_cache() -> None:
    load_market_rules.cache_clear()
