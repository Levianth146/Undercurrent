"""Ensure .env.example has no inline value#comment (systemd / dotenv traps)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = ROOT / ".env.example"

# KEY=value then whitespace then # comment on same line
INLINE_HASH = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*\S\s+#")


def test_env_example_no_inline_hash_comments() -> None:
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    bad = [ln for ln in text.splitlines() if INLINE_HASH.search(ln)]
    assert bad == [], "inline # comments not allowed:\n" + "\n".join(bad)
