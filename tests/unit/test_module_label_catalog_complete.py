"""Every MODULE_LOGIC_* name the API exposes has a Vietnamese and an English console label."""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import MagicMock

from undercurrent.common.versions import MODULE_LOGIC_VERSION
from undercurrent.ops.lock_status import lock_status_rows

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "web/src/i18n/moduleLabels.ts"
LOCK = ROOT / "docs/locks/hashes_lock.json"


def _exposed_refs() -> set[str]:
    """``ref`` of every module_logic row the API returns for a lock naming all modules."""
    lock = {f"MODULE_LOGIC_{m.upper()}": v for m, v in MODULE_LOGIC_VERSION.items()}
    lock |= {
        k: v
        for k, v in json.loads(LOCK.read_text("utf-8")).items()
        if k.startswith("MODULE_LOGIC_")
    }
    rows = lock_status_rows(MagicMock(), lock, engine_config_hash=None)
    return {str(r["ref"]) for r in rows if r["kind"] == "module_logic"}


def _backend_modules() -> set[str]:
    """Exposed refs, plus every versioned module and lock key (sim is not a row yet)."""
    keys = {
        k.removeprefix("MODULE_LOGIC_")
        for k in json.loads(LOCK.read_text("utf-8"))
        if k.startswith("MODULE_LOGIC_")
    }
    by_lower = {m.lower(): m for m in MODULE_LOGIC_VERSION}
    unknown = {k for k in keys if k.lower() not in by_lower}
    assert not unknown, f"lock names modules without a version: {sorted(unknown)}"
    return _exposed_refs() | set(MODULE_LOGIC_VERSION) | {by_lower[k.lower()] for k in keys}


def _table(source: str, name: str) -> dict[str, str]:
    table = re.search(rf"const {name}\b[^=]*= \{{(.*?)\n\}};", source, re.S)
    assert table is not None, name
    return dict(re.findall(r'^  ([A-Za-z0-9_]+): "([^"]+)",', table.group(1), re.M))


def test_every_exposed_module_logic_name_is_labelled_in_both_languages() -> None:
    modules = _backend_modules()
    assert {"bars", "A", "B", "sim"} <= modules
    assert {"bars", "A", "B"} <= _exposed_refs()
    source = CATALOG.read_text("utf-8")
    for lang in ("VI", "EN"):
        labels = _table(source, lang)
        missing = modules - set(labels)
        assert not missing, f"{lang}: {sorted(missing)}"
        raw = {m for m in modules if labels[m] == m}
        assert not raw, f"{lang} shows the internal name: {sorted(raw)}"
