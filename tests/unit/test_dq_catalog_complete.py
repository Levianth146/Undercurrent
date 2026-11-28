"""Every DQ issue_type the backend knows has a Vietnamese and an English console label."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "web/src/modules/dq/dqCatalog.ts"


def _backend_codes() -> set[str]:
    """issue_type literals in src/ plus the list documented in docs/schema.sql."""
    codes: set[str] = set()
    for path in (ROOT / "src/undercurrent").rglob("*.py"):
        codes.update(
            re.findall(r"""issue_type\s*=\s*["']([A-Z0-9_]+)["']""", path.read_text("utf-8"))
        )
    schema = (ROOT / "docs/schema.sql").read_text("utf-8")
    documented = re.search(r"issue_type TEXT NOT NULL,((?:\s*--[^\n]*\n)+)", schema)
    assert documented is not None
    codes.update(re.findall(r"[A-Z][A-Z_]{2,}", documented.group(1)))
    return codes


def _table_keys(source: str, name: str) -> set[str]:
    table = re.search(rf"const {name}\b[^=]*= \{{(.*?)\n\}};", source, re.S)
    assert table is not None, name
    return set(re.findall(r"^  ([A-Z0-9_]+):", table.group(1), re.M))


def test_every_backend_dq_code_is_labelled_in_both_languages() -> None:
    codes = _backend_codes()
    assert {"HOLDING_WEIGHT_BREACH", "CROSSED_OR_LOCKED_BOOK"} <= codes
    source = CATALOG.read_text("utf-8")
    for lang in ("VI", "EN"):
        missing = codes - _table_keys(source, lang)
        assert not missing, f"{lang}: {sorted(missing)}"
