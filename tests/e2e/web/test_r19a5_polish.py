"""F009 r19a5 — console-clean screenshots at walkthrough + standard viewports."""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app
from tests.e2e.web.test_empty_regions import REPORT_MODULES
from tests.e2e.web.test_layout_fill import _prepare_module
from tests.e2e.web.viewports import VIEWPORTS

# Live walkthrough size from the review brief, plus the usual report set.
R19A5_VPS: list[dict[str, int | str]] = [
    {"width": 1440, "height": 860, "tag": "1440x860"},
    *[vp for vp in VIEWPORTS if vp["tag"] in {"1146", "1366", "1920"}],
]

MODULES = list(REPORT_MODULES) + ["batch", "method"]


@pytest.mark.e2e_web
def test_r19a5_screenshots_console_clean(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    out.mkdir(parents=True, exist_ok=True)
    console_failures: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp in R19A5_VPS:
            page = browser.new_page(
                viewport={"width": int(vp["width"]), "height": int(vp["height"])}
            )
            errors: list[str] = []
            # Ignore benign network 404 noise (favicon / missing static); keep JS pageerrors.
            ignore = ("favicon", "Failed to load resource")

            page.on(
                "console",
                lambda msg, bag=errors, ign=ignore: (
                    bag.append(f"{msg.type}: {msg.text}")
                    if msg.type in {"error", "assert"}
                    and not any(x.lower() in msg.text.lower() for x in ign)
                    else None
                ),
            )
            page.on(
                "pageerror",
                lambda exc, bag=errors: bag.append(f"pageerror: {exc}"),
            )
            page.on(
                "response",
                lambda resp, bag=errors: (
                    bag.append(f"http {resp.status}: {resp.url}")
                    if resp.status >= 400
                    and "favicon" not in resp.url
                    and "/v1/" in resp.url
                    else None
                ),
            )

            goto_app(page, web_base_url)
            page.wait_for_selector("text=Undercurrent", timeout=15_000)
            page.get_by_test_id("theme-select").select_option("classic")
            page.get_by_test_id("lang-select").select_option("vi")
            page.get_by_test_id("context-date").fill("2026-11-19")
            page.get_by_test_id("context-slot").select_option("13:30")
            page.wait_for_timeout(400)

            for mid in MODULES:
                _prepare_module(page, mid)
                page.wait_for_timeout(500)
                for pos, frac in (("top", 0.0), ("middle", 0.45), ("bottom", 1.0)):
                    page.evaluate(
                        """([sel, f]) => {
                          const el = document.querySelector(sel);
                          if (!el) return;
                          const max = el.scrollHeight - el.clientHeight;
                          el.scrollTop = f >= 1 ? max : Math.floor(max * f);
                        }""",
                        [".uc-dock-panel", frac],
                    )
                    page.wait_for_timeout(200)
                    path = out / f"r19a5-{vp['tag']}-{mid}-{pos}.png"
                    page.screenshot(path=str(path), full_page=False)

            if errors:
                console_failures.append(f"{vp['tag']}: " + " | ".join(errors[:8]))
            page.close()
        browser.close()

    assert not console_failures, "console errors:\n" + "\n".join(console_failures)
