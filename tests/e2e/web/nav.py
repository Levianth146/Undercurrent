"""B1 console lives under /app — shared Playwright nav helpers."""

from __future__ import annotations

MODULE_WORKSPACE: dict[str, str] = {
    "overview": "front",
    "foreign": "front",
    "book": "front",
    "pretrade": "front",
    "blotter": "back",
    "portfolio": "back",
    "batch": "back",
    "riskOverview": "risk",
    "dq": "ops",
    "pipeline": "ops",
    "method": "ops",
}


def app_url(web_base_url: str, path: str = "/app/front/overview") -> str:
    base = web_base_url.rstrip("/")
    if not path.startswith("/"):
        path = "/" + path
    return f"{base}{path}"


def goto_app(page, web_base_url: str, path: str = "/app/front/overview") -> None:
    page.goto(app_url(web_base_url, path), wait_until="load", timeout=60_000)
    page.wait_for_selector('[data-testid="menu-bar"]', timeout=15_000)


def open_module(page, mid: str) -> None:
    """Switch workspace then click nav-{mid} (modules are workspace-scoped)."""
    ws = MODULE_WORKSPACE.get(mid, "front")
    page.get_by_test_id(f"ws-{ws}").click()
    page.get_by_test_id(f"nav-{mid}").click()
