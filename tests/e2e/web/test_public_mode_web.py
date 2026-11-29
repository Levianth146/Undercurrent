"""Public read-only site: no Ops, no write buttons, no refused calls, limits explained."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import Page, expect, sync_playwright
from tests.e2e.web.nav import app_url, goto_app

SIZES = ({"width": 1146, "height": 600}, {"width": 1920, "height": 1080})
PUBLIC_MODULES: list[tuple[str, str]] = [
    *(("front", m) for m in ("overview", "foreign", "book", "pretrade")),
    *(("back", m) for m in ("blotter", "portfolio", "batch")),
    *(("risk", m) for m in ("riskOverview", "foreign", "book")),
]
_I18N = Path(__file__).parents[3] / "web" / "src" / "i18n"


def _catalog(lang: str) -> dict[str, str]:
    return json.loads((_I18N / f"{lang}.json").read_text(encoding="utf-8"))


def _watch_api(page: Page, refused: list[str]) -> None:
    def on_response(response) -> None:
        if "/v1/" in response.url and response.status >= 400:
            refused.append(f"{response.status} {response.request.method} {response.url}")

    page.on("response", on_response)


def _open(page: Page, base: str, path: str, lang: str) -> None:
    goto_app(page, base, path)
    page.get_by_test_id("lang-select").select_option(lang)
    page.get_by_test_id("context-date").fill("2026-11-19")
    page.get_by_test_id("context-slot").select_option("10:30")


@pytest.mark.e2e_web
@pytest.mark.parametrize("size", SIZES, ids=lambda s: str(s["width"]))
@pytest.mark.parametrize("lang", ["vi", "en"])
def test_public_console_has_no_ops_and_no_writes(
    public_web_base_url: str, screenshot_dir: Path, size: dict[str, int], lang: str
) -> None:
    refused: list[str] = []
    writes: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=size)
        _watch_api(page, refused)
        page.on(
            "request",
            lambda r: writes.append(r.url)
            if "/v1/" in r.url and r.method != "GET" and not r.url.endswith("/v1/pretrade")
            else None,
        )
        _open(page, public_web_base_url, "/app/front/overview", lang)
        expect(page.get_by_test_id("ws-front")).to_be_visible()
        expect(page.get_by_test_id("ws-ops")).to_have_count(0)
        for ws, mid in PUBLIC_MODULES:
            page.get_by_test_id(f"ws-{ws}").click()
            page.get_by_test_id(f"nav-{mid}").click()
            page.wait_for_load_state("networkidle")
            for ops in ("dq", "pipeline", "method"):
                expect(page.get_by_test_id(f"nav-{ops}")).to_have_count(0)

        page.get_by_test_id("ws-front").click()
        page.get_by_test_id("nav-pretrade").click()
        note = page.get_by_test_id("pretrade-public-note")
        expect(note).to_have_text(_catalog(lang)["public.noOrders"], timeout=30_000)
        expect(page.get_by_test_id("pretrade-submit")).to_have_count(0)
        note.scroll_into_view_if_needed()
        page.screenshot(path=str(screenshot_dir / f"public-pretrade-{lang}-{size['width']}.png"))

        page.get_by_test_id("menu-cmdk").click()
        palette = page.get_by_test_id("cmdk")
        for key in ("nav.dq", "nav.pipeline", "nav.method"):
            expect(
                palette.get_by_text(f"{_catalog(lang)['cmdk.module']}: {_catalog(lang)[key]}")
            ).to_have_count(0)
        page.keyboard.press("Escape")

        for ops in ("dq", "pipeline", "method"):
            page.goto(app_url(public_web_base_url, f"/app/ops/{ops}"), wait_until="load")
            expect(page.get_by_test_id("not-found")).to_contain_text(
                _catalog(lang)["public.notFound"]
            )
            expect(page.get_by_test_id(f"nav-{ops}")).to_have_count(0)

        for marketing in ("on", "off"):
            page.evaluate("v => localStorage.setItem('uc.marketing', v)", marketing)
            page.goto(app_url(public_web_base_url, "/"), wait_until="load")
            page.wait_for_selector(f'[data-testid="landing"][data-marketing="{marketing}"]')
            page.wait_for_load_state("networkidle")
            expect(page.locator('a[href^="/app/ops"]')).to_have_count(0)
            expect(page.get_by_test_id("lp-plain-pipeline")).to_have_count(0)
        browser.close()
    assert writes == []
    assert refused == [], "the public console called refused endpoints"


def _refuse(status: int, code: str):
    """A route handler answering the way the public API refuses."""

    def handler(route) -> None:
        route.fulfill(
            status=status,
            headers={"Retry-After": "60"},
            content_type="application/json",
            body=json.dumps({"detail": {"error": code}}),
        )

    return handler


@pytest.mark.e2e_web
@pytest.mark.parametrize("size", SIZES, ids=lambda s: str(s["width"]))
def test_limit_refusals_are_explained_in_both_languages(
    public_web_base_url: str, screenshot_dir: Path, size: dict[str, int]
) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=size)
        _open(page, public_web_base_url, "/app/front/pretrade", "vi")
        page.wait_for_load_state("networkidle")
        for code, status, pattern in (
            ("RATE_LIMITED", 429, "**/v1/pretrade"),
            ("COMPUTE_BUSY", 503, "**/v1/pretrade"),
        ):
            page.route(pattern, _refuse(status, code))
            page.get_by_test_id("lang-select").select_option("vi")
            # A new slot re-runs the ticket.
            page.get_by_test_id("context-slot").select_option(
                "11:25" if status == 429 else "13:30"
            )
            for lang in ("vi", "en"):
                page.get_by_test_id("lang-select").select_option(lang)
                text = _catalog(lang)[f"limit.{code}"]
                expect(page.get_by_test_id("limit-notice")).to_have_text(text)
                expect(page.get_by_test_id("pretrade-error")).to_have_text(text)
                shot = f"limit-{status}-{lang}-{size['width']}.png"
                page.screenshot(path=str(screenshot_dir / shot))
            page.unroute(pattern)
        browser.close()
