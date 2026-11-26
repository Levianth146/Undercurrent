"""B2 landing at "/": Marketing Mode ON/OFF, real-data proof strip, layout at 4 widths."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import app_url, goto_app

VIEWPORTS = ((1146, 600), (1366, 768), (1920, 1080), (768, 1024))
SHOT_WIDTHS = {1146, 1920}

_CLIPPED_JS = """() => {
  const doc = document.documentElement;
  const out = { overflowX: doc.scrollWidth - window.innerWidth, clipped: [] };
  for (const el of document.querySelectorAll('[data-testid="landing"] *')) {
    if (!el.childElementCount && el.textContent.trim() && el.offsetParent !== null) {
      const cs = getComputedStyle(el);
      const hides = cs.overflowX === 'hidden' || cs.overflowX === 'clip'
        || cs.textOverflow === 'ellipsis';
      if (hides && el.scrollWidth > el.clientWidth + 1) {
        out.clipped.push(el.textContent.trim().slice(0, 40));
      }
    }
  }
  return out;
}"""


def _open_landing(page, base: str, marketing: str) -> None:
    page.goto(app_url(base, "/"), wait_until="load", timeout=60_000)
    page.evaluate("v => localStorage.setItem('uc.marketing', v)", marketing)
    page.reload(wait_until="load")
    page.wait_for_selector(f'[data-testid="landing"][data-marketing="{marketing}"]')
    if marketing == "on":
        page.wait_for_selector('[data-testid="lp-proof-locks"] >> text=/\\d/', timeout=20_000)
        page.wait_for_selector('[data-testid="lp-stop-tca"] >> text=/\\d/', timeout=20_000)
        page.wait_for_selector('[data-testid="lp-mod-a-example"] >> text=/\\d/', timeout=20_000)
    else:
        page.wait_for_selector('[data-testid="lp-plain-health"] >> text=/status/', timeout=20_000)
        page.wait_for_selector('[data-testid="lp-plain-pipeline"] table', timeout=20_000)
    page.wait_for_timeout(500)


@pytest.mark.e2e_web
def test_landing_layout_and_screenshots(web_base_url: str, screenshot_dir: Path) -> None:
    problems: list[str] = []
    shots: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for w, h in VIEWPORTS:
            page = browser.new_page(viewport={"width": w, "height": h})
            for marketing in ("on", "off"):
                _open_landing(page, web_base_url, marketing)
                res = page.evaluate(_CLIPPED_JS)
                if res["overflowX"] > 0:
                    problems.append(f"{w}x{h} {marketing}: overflow-x {res['overflowX']}px")
                if res["clipped"]:
                    problems.append(f"{w}x{h} {marketing}: clipped {res['clipped'][:5]}")
                if w in SHOT_WIDTHS:
                    path = screenshot_dir / f"b2-landing-{marketing}-{w}.png"
                    page.screenshot(path=str(path), full_page=False)
                    shots.append(path)
            page.close()
        browser.close()
    assert problems == [], "\n".join(problems)
    assert all(s.is_file() and s.stat().st_size > 1000 for s in shots)


@pytest.mark.e2e_web
def test_landing_facts_match_api(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        _open_landing(page, web_base_url, "on")
        facts = page.evaluate("async () => (await (await fetch('/v1/landing')).json()).data")
        sym = facts["symbols"]
        assert (
            page.get_by_test_id("lp-proof-symbols")
            .inner_text()
            .find(str(sym["equities"] + sym["indices"]))
            >= 0
        )
        assert (
            str(facts["sessions"]["collected"])
            in page.get_by_test_id("lp-proof-sessions").inner_text()
        )
        locks = page.get_by_test_id("lp-proof-locks").inner_text()
        assert f"{facts['locks']['match']}/{facts['locks']['total']}" in locks

        stops = page.locator('[data-testid^="lp-stop-"]:not([data-testid="lp-stop-ops"])')
        assert stops.count() == 6
        for i in range(6):
            href = stops.nth(i).locator("a").first.get_attribute("href") or ""
            assert "order=42" in href, href

        curl = page.get_by_test_id("lp-quickstart").inner_text()
        assert "<API_KEY>" in curl and "/v1/orders/42/lifecycle" in curl
        for banned in ("Bearer ", "secret", "password"):
            assert banned not in curl
        browser.close()


@pytest.mark.e2e_web
def test_marketing_toggle_persists_and_wordmark(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        _open_landing(page, web_base_url, "on")
        page.get_by_test_id("lp-marketing-toggle").click()
        page.wait_for_selector('[data-testid="landing"][data-marketing="off"]')
        assert page.get_by_test_id("lp-plain").inner_text().startswith("Không marketing.")
        page.reload(wait_until="load")
        page.wait_for_selector('[data-testid="landing"][data-marketing="off"]')
        assert page.evaluate("localStorage.getItem('uc.marketing')") == "off"
        assert page.locator("textarea, [data-testid*='chat']").count() == 0

        page.get_by_test_id("lp-plain-console").click()
        page.wait_for_selector('[data-testid="menu-bar"]', timeout=15_000)
        page.get_by_test_id("wordmark").click()
        page.wait_for_selector('[data-testid="landing"][data-marketing="off"]', timeout=10_000)
        assert page.evaluate("location.pathname") == "/"

        page.get_by_test_id("lp-marketing-toggle").click()
        page.wait_for_selector('[data-testid="landing"][data-marketing="on"]')
        page.get_by_test_id("lp-cta-method").click()
        page.wait_for_selector('[data-testid="menu-bar"]', timeout=15_000)
        assert page.evaluate("location.pathname") == "/app/ops/method"
        goto_app(page, web_base_url, "/app/front/overview")
        browser.close()
