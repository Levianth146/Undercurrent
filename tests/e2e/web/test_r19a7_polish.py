"""F009 r19a7 — owner viewport 1146×600 primary; empty-region + screenshots."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app
from tests.e2e.web.test_empty_regions import REPORT_MODULES, _scan_empty_regions
from tests.e2e.web.test_layout_fill import _prepare_module
from tests.e2e.web.viewports import VIEWPORTS

R19A7_VPS: list[dict[str, int | str]] = [
    *[vp for vp in VIEWPORTS if vp["tag"] in {"1146", "1920"}],
]

MODULES = list(REPORT_MODULES) + ["batch", "method"]


def _scroll_panel(page, frac: float) -> None:
    page.evaluate(
        """([sel, f]) => {
          const el = document.querySelector(sel);
          if (!el) return;
          const max = el.scrollHeight - el.clientHeight;
          el.scrollTop = f >= 1 ? max : Math.floor(max * f);
        }""",
        ["[data-testid$='-panel'], .uc-panel-stack, main", frac],
    )


def _assert_no_hscroll(page, tag: str, mid: str) -> None:
    bad = page.evaluate(
        """() => {
          const root = document.documentElement;
          const body = document.body;
          const w = window.innerWidth;
          if (root.scrollWidth > w + 1 || body.scrollWidth > w + 1) {
            return { root: root.scrollWidth, body: body.scrollWidth, w };
          }
          return null;
        }"""
    )
    assert bad is None, f"horizontal scroll at {tag}/{mid}: {bad}"


@pytest.mark.e2e_web
def test_r19a7_screenshots_and_empty_regions(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    out.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []
    report: dict[str, list[dict]] = {}

    assert any(vp["tag"] == "1146" for vp in VIEWPORTS), "1146 must be primary VIEWPORTS entry"

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp in R19A7_VPS:
            tag = str(vp["tag"])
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

            for mid in MODULES:
                _prepare_module(page, mid)
                page.wait_for_timeout(500)
                # Empty-region scan only for report modules (batch/method layout differs).
                if tag == "1146" and mid in REPORT_MODULES:
                    hits = _scan_empty_regions(page)
                    key = f"{tag}-{mid}"
                    report[key] = hits
                    if hits:
                        failures.append(f"{key}: {hits}")
                    _assert_no_hscroll(page, tag, mid)
                for pos, frac in (("top", 0.0), ("middle", 0.45), ("bottom", 1.0)):
                    _scroll_panel(page, frac)
                    page.wait_for_timeout(200)
                    path = out / f"r19a7-{tag}-vi-classic-{mid}-{pos}.png"
                    page.screenshot(path=str(path), full_page=False)
            page.close()
        browser.close()

    (out / "r19a7-empty-regions.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    assert not failures, "empty regions:\n" + "\n".join(failures)
