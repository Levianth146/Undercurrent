"""B3 visual theme: tokens, both themes, landing mini view, missing-data honesty."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import app_url, goto_app, open_module
from tests.e2e.web.test_b2_landing import _CLIPPED_JS, VIEWPORTS, _open_landing
from tests.e2e.web.test_layout_fill import _prepare_module

NO_DATA = "Không có dữ liệu"
THEMES = (("classic", "sang"), ("desk", "toi"))
SHOT_MODULES = (
    ("front", "overview"),
    ("back", "blotter"),
    ("risk", "riskOverview"),
    ("ops", "dq"),
    ("front", "pretrade"),
)

# Every visible box: corner radius ≤ 6px (round status dots excepted by size).
_RADIUS_JS = """() => {
  const bad = [];
  for (const el of document.querySelectorAll('body *')) {
    const r = el.getBoundingClientRect();
    if (r.width <= 12 || r.height <= 12) continue;
    const v = getComputedStyle(el).borderTopLeftRadius;
    if (parseFloat(v) > 6) bad.push(`${el.tagName}.${el.className} ${v}`);
  }
  return bad.slice(0, 8);
}"""


@pytest.mark.e2e_web
def test_console_defaults_dark_with_dense_grid(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url, "/app/risk/riskOverview")
        assert page.evaluate("document.documentElement.dataset.theme") == "desk"
        page.wait_for_selector(".ag-theme-uc .ag-center-cols-container .ag-row", timeout=20_000)
        row = page.locator(".ag-theme-uc .ag-center-cols-container .ag-row").first
        assert round(row.bounding_box()["height"]) == 28  # type: ignore[index]
        assert page.evaluate(_RADIUS_JS) == []

        # Aligned numbers: the numeric face renders equal-width digits.
        widths = page.evaluate(
            """async () => {
              await document.fonts.ready;
              return ['1111111111', '0000000000'].map((s) => {
                const el = document.createElement('span');
                el.style.cssText = 'font-family:var(--font-num);font-size:20px;position:absolute';
                el.textContent = s;
                document.body.appendChild(el);
                const w = el.getBoundingClientRect().width;
                el.remove();
                return w;
              });
            }"""
        )
        assert abs(widths[0] - widths[1]) < 0.5, widths

        # A live theme switch restyles the grid (not only the chrome).
        header_bg = (
            "getComputedStyle(document.querySelector('.ag-theme-uc .ag-header')).backgroundColor"
        )
        dark = page.evaluate(header_bg)
        page.get_by_test_id("theme-select").select_option("classic")
        page.wait_for_timeout(300)
        assert page.evaluate(header_bg) != dark
        browser.close()


@pytest.mark.e2e_web
def test_landing_hero_mini_view_switch_and_ssi_wording(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        _open_landing(page, web_base_url, "on")
        live = page.get_by_test_id("lp-hero-live")
        live.locator("svg path").first.wait_for(timeout=20_000)
        box = live.bounding_box()
        assert box is not None and box["x"] >= 1146 / 2 - 24 and box["y"] < 300

        ex = page.evaluate("async () => (await (await fetch('/v1/method/examples')).json()).data")
        assert ex["foreign_accum"]["symbol"] in live.inner_text()
        bp = ex["book_pull"]
        if bp and bp["symbol"] == "SSI":
            text = page.get_by_test_id("lp-mod-b-example").inner_text()
            assert text.startswith("Mã SSI (CTCP Chứng khoán SSI)"), text

        switch = page.get_by_test_id("lp-marketing-toggle")
        assert switch.get_attribute("role") == "switch"
        assert switch.get_attribute("aria-checked") == "true"
        assert page.locator('[data-testid="landing"] input[type="checkbox"]').count() == 0
        switch.press("Space")
        page.wait_for_selector('[data-testid="landing"][data-marketing="off"]')
        assert switch.get_attribute("aria-checked") == "false"
        browser.close()


_EMPTY_LANDING = {
    "sessions": {"collected": 0, "first": None, "last": None},
    "symbols": {"equities": 0, "indices": 0},
    "alerts_last_session": {"session_date": None, "A": 0, "B": 0},
    "last_ingest_at": None,
    "locks": {"match": 0, "mismatch": 0, "unknown": 0, "total": 0},
    "engine_config_hash": None,
    "dq": {"session_date": None, "by_severity": {}},
    "endpoints": [],
}


def _fulfil(data: object):
    def handler(route) -> None:
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"data": data, "quality": "NO_DATA", "mode": "REPLAY"}),
        )

    return handler


@pytest.mark.e2e_web
def test_landing_missing_data_never_zero_and_fits(web_base_url: str, screenshot_dir: Path) -> None:
    problems: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for w, h in VIEWPORTS:
            page = browser.new_page(viewport={"width": w, "height": h})
            page.route("**/v1/landing*", _fulfil(_EMPTY_LANDING))
            page.route("**/v1/method/examples*", _fulfil({}))
            page.route("**/v1/orders/42/lifecycle*", _fulfil({"steps": []}))
            page.goto(app_url(web_base_url, "/"), wait_until="load")
            page.wait_for_selector(f'[data-testid="lp-proof-locks"] >> text={NO_DATA}')
            for cell in ("sessions", "symbols", "alerts", "ingest", "locks"):
                value = page.get_by_test_id(f"lp-proof-{cell}").locator(".uc-lp-proof-value")
                if value.inner_text() != NO_DATA:
                    problems.append(f"{w} strip {cell}: {value.inner_text()!r}")
            for row in ("locks", "hash", "dq"):
                text = page.get_by_test_id(f"lp-trust-{row}").locator("dd").inner_text()
                if NO_DATA not in text or "0 " in text:
                    problems.append(f"{w} trust {row}: {text!r}")
            assert NO_DATA in page.get_by_test_id("lp-hero-live").inner_text()
            res = page.evaluate(_CLIPPED_JS)
            spill = page.evaluate(
                """() => [...document.querySelectorAll('.uc-lp-proof-cell > span')]
                  .filter((s) => s.getBoundingClientRect().right
                    > s.parentElement.getBoundingClientRect().right + 0.5)
                  .map((s) => s.textContent)"""
            )
            if res["overflowX"] > 0 or res["clipped"] or spill:
                problems.append(f"{w}x{h}: {res} spill={spill}")
            if w == 1146:
                page.screenshot(path=str(screenshot_dir / "b3-landing-empty-1146.png"))
            page.close()
        browser.close()
    assert problems == [], "\n".join(problems)


@pytest.mark.e2e_web
def test_pretrade_portfolio_select_hides_scratch_books(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url, "/app/front/pretrade")
        select = page.get_by_test_id("pretrade-portfolio")
        select.locator("option").first.wait_for(state="attached", timeout=20_000)
        page.wait_for_timeout(500)
        codes = select.locator("option").evaluate_all("els => els.map((e) => e.value)")
        assert "sim_default" in codes
        assert not [c for c in codes if c.lower().startswith(("scratch", "test"))], codes
        browser.close()


@pytest.mark.e2e_web
def test_b3_screenshots_both_themes_1146(web_base_url: str, screenshot_dir: Path) -> None:
    shots: list[Path] = []
    problems: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for theme, tag in THEMES:
            page = browser.new_page(viewport={"width": 1146, "height": 600})
            page.goto(app_url(web_base_url, "/"), wait_until="load")
            page.evaluate("v => localStorage.setItem('uc.theme', v)", theme)
            for marketing in ("on", "off"):
                _open_landing(page, web_base_url, marketing)
                if marketing == "on":
                    page.get_by_test_id("lp-hero-live").locator("svg path").first.wait_for()
                path = screenshot_dir / f"b3-{tag}-landing-{marketing}-1146.png"
                page.screenshot(path=str(path))
                shots.append(path)

            goto_app(page, web_base_url)
            page.get_by_test_id("lang-select").select_option("vi")
            page.get_by_test_id("context-date").fill("2026-11-19")
            page.get_by_test_id("context-slot").select_option("10:30")
            page.wait_for_timeout(400)
            for ws, mid in SHOT_MODULES:
                open_module(page, mid)
                _prepare_module(page, mid)
                page.wait_for_timeout(700)
                assert page.evaluate("document.documentElement.dataset.theme") == theme
                bad = page.evaluate(_RADIUS_JS)
                if bad:
                    problems.append(f"{tag} {mid} radius: {bad}")
                over = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                if over > 0:
                    problems.append(f"{tag} {mid} overflow-x {over}px")
                name = "pretrade" if mid == "pretrade" else f"ws-{ws}"
                path = screenshot_dir / f"b3-{tag}-{name}-1146.png"
                page.screenshot(path=str(path))
                shots.append(path)
            page.close()
        browser.close()
    assert problems == [], "\n".join(problems)
    assert len(shots) == 14 and all(s.stat().st_size > 1000 for s in shots)
