"""vi -> en -> vi on every workspace: no stuck loading, no Vietnamese text in the en view."""

from __future__ import annotations

import re

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app
from tests.e2e.web.test_vi_dom_denylist import _CHART_STRINGS_JS

# Every (workspace, module) pair of web/src/app/workspaces.ts.
WORKSPACE_MODULES: list[tuple[str, str]] = [
    *(("front", m) for m in ("overview", "foreign", "book", "pretrade")),
    *(("back", m) for m in ("blotter", "portfolio", "batch")),
    *(("risk", m) for m in ("riskOverview", "foreign", "book")),
    *(("ops", m) for m in ("dq", "pipeline", "method")),
]
SIZES = ({"width": 1146, "height": 600}, {"width": 1920, "height": 1080})

# Letters that only occur in Vietnamese text here (tickers and English UI are ASCII).
_VI_CHARS = re.compile(
    "[ăâđêôơưĂÂĐÊÔƠƯ"
    "àảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ]",
    re.I,
)
_LOADING = {"vi": ("Loading…",), "en": ("Đang tải",)}
_ANY_LOADING = ("Đang tải", "Loading…", "Loading...")

# Visible text + tooltips. The language picker names each language in itself.
_TEXT_JS = """() => {
  const parts = [document.body.innerText || ''];
  for (const el of document.querySelectorAll('[title], [aria-label], [placeholder]')) {
    if (!el.getClientRects().length) continue;
    for (const a of ['title', 'aria-label', 'placeholder']) {
      const v = el.getAttribute(a);
      if (v) parts.push(v);
    }
  }
  let txt = parts.join('\\n');
  for (const el of document.querySelectorAll('[data-testid="lang-select"], [data-raw="true"]')) {
    const raw = el.innerText || '';
    if (raw) txt = txt.split(raw).join(' ');
  }
  return txt;
}"""


def _settle(page) -> None:
    page.wait_for_load_state("networkidle", timeout=60_000)
    page.wait_for_timeout(600)


def _wait_no_loading(page) -> list[str]:
    """Return loading strings still on screen once requests have had time to finish."""
    left: list[str] = []
    for _ in range(40):
        txt = page.evaluate(_TEXT_JS)
        left = [s for s in _ANY_LOADING if s in txt]
        if not left:
            return []
        page.wait_for_timeout(500)
    return left


def _vi_lines(text: str) -> list[str]:
    return sorted({ln.strip()[:90] for ln in text.splitlines() if _VI_CHARS.search(ln)})


def _check(page, lang: str, where: str, hits: list[str]) -> None:
    stuck = _wait_no_loading(page)
    if stuck:
        hits.append(f"{where} [{lang}] stuck loading: {stuck}")
    text = page.evaluate(_TEXT_JS)
    for s in _LOADING[lang]:
        if s in text:
            hits.append(f"{where} [{lang}] other-language loading text: {s!r}")
    if lang == "en":
        chart = "\n".join(page.evaluate(_CHART_STRINGS_JS))
        bad = _vi_lines(text) + [f"chart: {ln}" for ln in _vi_lines(chart)]
        if bad:
            hits.append(f"{where} [en] Vietnamese text: {bad[:8]}")


@pytest.mark.e2e_web
@pytest.mark.parametrize("size", SIZES, ids=lambda s: str(s["width"]))
def test_lang_round_trip_every_workspace(web_base_url: str, size: dict[str, int]) -> None:
    hits: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=size)
        goto_app(page, web_base_url)
        page.get_by_test_id("lang-select").select_option("vi")
        page.get_by_test_id("context-date").fill("2026-11-19")
        page.get_by_test_id("context-slot").select_option("10:30")
        for ws, mid in WORKSPACE_MODULES:
            page.get_by_test_id(f"ws-{ws}").click()
            page.get_by_test_id(f"nav-{mid}").click()
            page.wait_for_selector(f'[data-testid="dock-panel-{mid}"]', timeout=20_000)
            _settle(page)
            where = f"{ws}/{mid}"
            _check(page, "vi", where, hits)
            for lang in ("en", "vi"):
                page.get_by_test_id("lang-select").select_option(lang)
                _settle(page)
                _check(page, lang, where, hits)
        browser.close()
    assert hits == [], "language switch defects:\n" + "\n".join(hits)


# Modules whose queries are keyed by the context date: changing it shows loading states again.
_DATE_KEYED = [
    (ws, m)
    for ws, m in WORKSPACE_MODULES
    if m in {"overview", "foreign", "book", "portfolio", "riskOverview", "dq"}
]


@pytest.mark.e2e_web
@pytest.mark.parametrize("size", SIZES, ids=lambda s: str(s["width"]))
def test_loading_text_follows_language_switched_after_mount(
    web_base_url: str, size: dict[str, int]
) -> None:
    """Grids mounted in vi, switched to en, then reloading data must say "Loading…".

    API requests are held (not delayed by a timer) so the loading state is observable.
    """
    hits: list[str] = []
    held: list = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=size)
        goto_app(page, web_base_url)
        page.get_by_test_id("context-slot").select_option("10:30")
        for ws, mid in _DATE_KEYED:
            page.get_by_test_id("lang-select").select_option("vi")
            page.get_by_test_id("context-date").fill("2026-11-19")
            page.get_by_test_id(f"ws-{ws}").click()
            page.get_by_test_id(f"nav-{mid}").click()
            page.wait_for_selector(f'[data-testid="dock-panel-{mid}"]', timeout=20_000)
            _settle(page)
            page.get_by_test_id("lang-select").select_option("en")
            page.route("**/v1/**", lambda route: held.append(route))
            page.get_by_test_id("context-date").fill("2026-11-18")
            page.wait_for_timeout(700)
            text = page.evaluate(_TEXT_JS)
            if "Đang tải" in text:
                hits.append(f"{ws}/{mid}: en view shows 'Đang tải…' while reloading")
            while held:
                held.pop().continue_()
            page.unroute("**/v1/**")
            _settle(page)
            _check(page, "en", f"{ws}/{mid} after reload", hits)
        browser.close()
    assert hits == [], "language switch defects:\n" + "\n".join(hits)
