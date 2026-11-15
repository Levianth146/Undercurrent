"""Guard: no NEO order/trading/asset endpoint paths in src/."""

from __future__ import annotations

import re
from pathlib import Path

FORBIDDEN = re.compile(
    r"""['"][^'"]*(/orders?|/trading/|/asset|/account|/portfolio)[^'"]*['"]""",
    re.IGNORECASE,
)

# rest.py documents FORBIDDEN pattern — exclude that definition line by requiring path-like quotes
SRC = Path(__file__).resolve().parents[1] / "src"


def test_no_trading_endpoint_literals() -> None:
    hits: list[str] = []
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), 1):
            if "FORBIDDEN" in line or "refusing non-market" in line:
                continue
            # skip the guard regex definition itself
            if "orders?" in line and "portfolio" in line and "modify" in line:
                continue
            if FORBIDDEN.search(line):
                hits.append(f"{path}:{i}:{line.strip()}")
    assert hits == [], "forbidden trading paths:\n" + "\n".join(hits)
