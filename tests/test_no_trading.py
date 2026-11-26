"""Guard: no NEO order/trading/asset endpoint paths in src/."""

from __future__ import annotations

import re
from pathlib import Path

FORBIDDEN = re.compile(
    r"""['"][^'"]*(/orders?|/trading/|/asset|/account|/portfolio)[^'"]*['"]""",
    re.IGNORECASE,
)

SRC = Path(__file__).resolve().parents[1] / "src"


def _is_undercurrent_v1_route(path: Path, line: str) -> bool:
    """F008 sim portfolio/orders live under /v1 — not NEO trading paths."""
    if "undercurrent/api/" not in str(path).replace("\\", "/"):
        return False
    return (
        "/v1/" in line
        or "/sim/orders" in line
        or "/orders/" in line  # read-only lifecycle under /v1 (B1)
        or "/portfolio/" in line
        or line.strip() == '@router.get("/portfolios")'  # read-only sim portfolio list (B2)
        or 'prefix="/v1"' in line
        or "prefix='/v1'" in line
    )


def test_no_trading_endpoint_literals() -> None:
    hits: list[str] = []
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), 1):
            if "FORBIDDEN" in line or "refusing non-market" in line:
                continue
            if "orders?" in line and "portfolio" in line and "modify" in line:
                continue
            if _is_undercurrent_v1_route(path, line):
                continue
            if FORBIDDEN.search(line):
                hits.append(f"{path}:{i}:{line.strip()}")
    assert hits == [], "forbidden trading paths:\n" + "\n".join(hits)


def test_api_has_no_neo_trading_hosts() -> None:
    """api/ must not hardcode NEO trading/order URL path segments on neo hosts."""
    api = SRC / "undercurrent" / "api"
    if not api.is_dir():
        return
    neoish = re.compile(r"neoapi|vpbanks.*/(orders?|trading|asset|account)", re.I)
    hits: list[str] = []
    for path in api.rglob("*.py"):
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if neoish.search(line):
                hits.append(f"{path}:{i}:{line.strip()}")
    assert hits == [], "NEO trading references in api/:\n" + "\n".join(hits)
