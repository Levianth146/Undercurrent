"""F009 r19a4 — screenshots at 3 viewports; empty-region green."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app
from tests.e2e.web.test_empty_regions import REPORT_MODULES, _scan_empty_regions
from tests.e2e.web.test_layout_fill import _prepare_module
from tests.e2e.web.viewports import VIEWPORTS


@pytest.mark.e2e_web
def test_r19a4_screenshots_and_empty_regions(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    out.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []
    report: dict[str, list[dict]] = {}
    scroll_vps = [vp for vp in VIEWPORTS if vp["tag"] in {"1146", "1366", "1920"}]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp in scroll_vps:
            page = browser.new_page(
                viewport={"width": int(vp["width"]), "height": int(vp["height"])}
            )
            goto_app(page, web_base_url)
            page.wait_for_selector("text=Undercurrent", timeout=15_000)
            page.get_by_test_id("theme-select").select_option("classic")
            page.get_by_test_id("lang-select").select_option("vi")
            page.get_by_test_id("context-date").fill("2026-11-19")
            page.get_by_test_id("context-slot").select_option("13:30")
            page.wait_for_timeout(400)

            for mid in REPORT_MODULES:
                _prepare_module(page, mid)
                page.wait_for_timeout(400)
                hits = _scan_empty_regions(page)
                key = f"{vp['tag']}-{mid}"
                report[key] = hits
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
                    path = out / f"r19a4-{vp['tag']}-{mid}-{pos}.png"
                    page.screenshot(path=str(path), full_page=False)
                tall = [
                    h
                    for h in hits
                    if str(h.get("kind", "")).startswith("vertical_gap")
                    and h.get("height", 0) >= 120
                ]
                wide = [
                    h
                    for h in hits
                    if h.get("kind") == "horizontal_empty" and h.get("frac", 0) > 0.25
                ]
                if tall or wide:
                    failures.append(f"{key}: tall={tall} wide={wide}")

            # Also capture batch + method for visual review (no empty-region scan)
            for mid in ("batch", "method"):
                _prepare_module(page, mid)
                page.wait_for_timeout(400)
                path = out / f"r19a4-{vp['tag']}-{mid}-top.png"
                page.screenshot(path=str(path), full_page=False)

            page.close()
        browser.close()

    (out / "r19a4-empty-regions.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    assert not failures, "empty regions:\n" + "\n".join(failures)
