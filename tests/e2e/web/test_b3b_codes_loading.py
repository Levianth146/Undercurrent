"""B3b: no raw codes in the vi DOM; a pending request reads as loading, never as missing."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import MODULE_WORKSPACE, app_url, goto_app
from tests.e2e.web.test_b2_landing import _open_landing
from tests.e2e.web.test_layout_fill import MODULES, _prepare_module
from tests.e2e.web.test_vi_dom_denylist import SLOTS, _dom_text

CODE_TOKEN = re.compile(r"\b[A-Z_]{3,}\b")

# Domain codes and acronyms that stay untranslated (docs/DESIGN.md). Tickers come from the API.
ALLOWED = {
    # venues, indices, sources
    "HOSE", "HNX", "UPCOM", "VNINDEX", "VN30F", "VNX", "NEO", "SSI", "CTCP",
    # market and finance terms
    "VND", "ATO", "ATC", "VWAP", "TWAP", "ADV", "NAV", "MTM", "TCA", "OBI", "WOBI",
    "HHI", "CUSUM", "FIFO",
    # data and software terms
    "KPI", "API", "GET", "POST", "CSV", "PNG", "GMT", "RTT", "SLA", "UTC",
}


def _tickers(page) -> set[str]:
    return set(
        page.evaluate(
            "async () => (await (await fetch('/v1/symbols')).json()).data.map((r) => r.symbol)"
        )
    )


def _code_tokens(text: str, tickers: set[str]) -> set[str]:
    return {t for t in CODE_TOKEN.findall(text) if t not in ALLOWED and t not in tickers}


@pytest.mark.e2e_web
def test_vi_dom_has_no_raw_code_tokens(web_base_url: str) -> None:
    found: dict[str, list[str]] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        goto_app(page, web_base_url)
        page.get_by_test_id("lang-select").select_option("vi")
        tickers = _tickers(page)
        for date, slot in SLOTS:
            page.get_by_test_id("context-date").fill(date)
            page.get_by_test_id("context-slot").select_option(slot)
            page.wait_for_timeout(400)
            for mid in MODULES:
                _prepare_module(page, mid)
                page.wait_for_timeout(700)
                if mid == "dq":
                    toggle = page.get_by_test_id("dq-tech-toggle")
                    if toggle.count():
                        toggle.click()
                for tok in _code_tokens(_dom_text(page), tickers):
                    found.setdefault(tok, []).append(f"{mid} {date}")
        for marketing in ("on", "off"):
            _open_landing(page, web_base_url, marketing)
            for tok in _code_tokens(_dom_text(page), tickers):
                found.setdefault(tok, []).append(f"landing {marketing}")
        browser.close()
    assert not found, {k: v[:3] for k, v in sorted(found.items())}


# A dash standing where a value belongs. Prose dashes ("A — B") have words on both sides.
_PLACEHOLDER = re.compile(r"(?:^|[:·×/(\[]\s*)—(?=\s*(?:$|ms\b|[·×/,)\]%]))", re.M)
_MISSING = ("Không có dữ liệu", "không có dữ liệu")

_VISIBLE_DASHES = """() => {
  const out = [];
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const el = n.parentElement;
    if (n.textContent.trim() !== '—' || !el.getClientRects().length) continue;
    const host = el.closest('[data-testid]');
    out.push(`${host ? host.dataset.testid : '?'} <${el.tagName.toLowerCase()} `
      + `class="${el.className}">`);
  }
  return out;
}"""


def _loading_problems(page, label: str) -> list[str]:
    text = page.evaluate("document.body.innerText")
    out = [f"{label}: missing-data text {m!r}" for m in _MISSING if m in text]
    for line in text.splitlines():
        if _PLACEHOLDER.search(line.strip()):
            out.append(f"{label}: dash in {line.strip()[:90]!r}")
    out += [f"{label}: dash node {where}" for where in page.evaluate(_VISIBLE_DASHES)]
    return out


def _hold(_route) -> None:
    """Leave the request in flight."""


@pytest.mark.e2e_web
def test_pending_requests_never_read_as_missing(web_base_url: str, screenshot_dir: Path) -> None:
    problems: list[str] = []
    paths = [f"/app/{MODULE_WORKSPACE[m]}/{m}" for m in MODULES]
    paths.append("/app/back/blotter?order=42")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1146, "height": 600})
        context.route("**/v1/**", _hold)
        for path in paths:
            page = context.new_page()
            page.goto(app_url(web_base_url, path), wait_until="load")
            page.wait_for_selector('[data-testid="menu-bar"]')
            page.wait_for_timeout(900)
            problems += _loading_problems(page, path)
            if "Đang tải" not in page.evaluate("document.body.innerText"):
                problems.append(f"{path}: no loading state")
            if path.endswith(("/dq", "/riskOverview")):
                name = path.rsplit("/", 1)[1]
                page.screenshot(path=str(screenshot_dir / f"b3b-loading-{name}-1146.png"))
            page.close()
        for marketing in ("on", "off"):
            page = context.new_page()
            page.add_init_script(f"localStorage.setItem('uc.marketing', '{marketing}')")
            page.goto(app_url(web_base_url, "/"), wait_until="load")
            page.wait_for_selector('[data-testid="landing"]')
            page.wait_for_timeout(900)
            problems += _loading_problems(page, f"landing {marketing}")
            page.close()
        browser.close()
    assert not problems, "\n".join(dict.fromkeys(problems))


# Detail requests stay pending while the lists around them have already answered.
_DETAIL = re.compile(
    r"/v1/(sim/orders/\d+|orders/\d+/lifecycle|foreign/[\d-]+/[A-Z0-9]+|"
    r"book/[\d-]+/(timeline|terrain)|pretrade|batch-eval/[^?]|portfolio/[^/]+/analysis|dq/trend)"
)

# Per module: the areas fed by a held request, and results that must not exist yet. Cells
# filled by an answered list may rightly read "—" (a cancelled order has no cost figure).
_WAITING: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "blotter": (
        ('[data-testid="lifecycle-strip"]', '[data-testid="blotter-summary-band"]'),
        ('[data-testid="order-detail"]',),
    ),
    "foreign": (('[data-testid="foreign-detail-chart"]',), ()),
    "book": (('[data-uc-section="book-timeline"]',), ()),
    "pretrade": (('[data-testid="dock-panel-pretrade"]',), ()),
    "batch": (('[data-testid="dock-panel-batch"]',), ('[data-testid="batch-totals"]',)),
    "portfolio": (('[data-testid="portfolio-pnl-ledger"]',), ()),
    "dq": (('[data-testid="dq-trend"]',), ()),
}


@pytest.mark.e2e_web
def test_pending_detail_requests_never_read_as_missing(web_base_url: str) -> None:
    problems: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1146, "height": 600})
        context.route(_DETAIL, _hold)
        for mid, (areas, absent) in _WAITING.items():
            page = context.new_page()
            suffix = "?order=42" if mid == "blotter" else ""
            page.goto(app_url(web_base_url, f"/app/{MODULE_WORKSPACE[mid]}/{mid}{suffix}"))
            for selector in areas:
                area = page.locator(selector)
                area.wait_for(state="attached", timeout=20_000)
                page.wait_for_timeout(1500)
                text = area.inner_text()
                if "Đang tải" not in text:
                    problems.append(f"{mid} {selector}: no loading state")
                for line in text.splitlines():
                    if _PLACEHOLDER.search(line.strip()):
                        problems.append(f"{mid} {selector}: dash in {line.strip()[:90]!r}")
                problems += [f"{mid} {selector}: {m!r}" for m in _MISSING if m in text]
            problems += [f"{mid}: {sel} shown early" for sel in absent if page.locator(sel).count()]
            page.close()
        browser.close()
    assert not problems, "\n".join(dict.fromkeys(problems))


@pytest.mark.e2e_web
def test_landing_facts_pending_after_the_rest_has_answered(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        page.route("**/v1/landing", _hold)
        page.add_init_script("localStorage.setItem('uc.marketing', 'on')")
        page.goto(app_url(web_base_url, "/"), wait_until="load")
        page.wait_for_selector('[data-testid="lp-stop-ops"]', timeout=20_000)
        problems = _loading_problems(page, "landing, facts pending")
        assert "Đang tải" in page.get_by_test_id("lp-stop-ops").inner_text()
        browser.close()
    assert not problems, "\n".join(dict.fromkeys(problems))


# Columns that do not fit, and cells whose text is cut, in one AG grid.
_GRID_FIT = """(testId) => {
  const root = document.querySelector(`[data-testid="${testId}"]`);
  const view = root.querySelector('.ag-center-cols-viewport');
  const body = root.querySelector('.ag-body-viewport');
  const out = [];
  if (view.scrollWidth > view.clientWidth + 1) {
    out.push(`columns ${view.scrollWidth}px in ${view.clientWidth}px`);
  }
  const bar = body.offsetWidth - body.clientWidth;
  const right = body.getBoundingClientRect().right - bar;
  for (const cell of root.querySelectorAll('.ag-cell[col-id="severity"]')) {
    if (cell.getBoundingClientRect().right > right + 0.5
        || cell.scrollWidth > cell.clientWidth + 1) {
      out.push(`severity clipped: ${cell.textContent}`);
      break;
    }
  }
  const texts = '.ag-header-cell-text, .ag-cell:not(.ag-cell-wrap-text)';
  for (const el of root.querySelectorAll(texts)) {
    if (el.scrollWidth > el.clientWidth + 1) out.push(`cut: ${el.textContent.trim()}`);
  }
  return [...new Set(out)];
}"""


@pytest.mark.e2e_web
def test_risk_tables_fit_with_scrollbars_and_screenshots(
    web_base_url: str, screenshot_dir: Path
) -> None:
    problems: list[str] = []
    with sync_playwright() as p:
        # Headless hides scrollbars by default; a desktop browser gives them ~15px.
        browser = p.chromium.launch(ignore_default_args=["--hide-scrollbars"])
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url)
        page.get_by_test_id("lang-select").select_option("vi")
        page.get_by_test_id("context-date").fill("2026-11-19")
        page.get_by_test_id("context-slot").select_option("10:30")
        page.wait_for_timeout(400)
        for theme, tag in (("desk", "toi"), ("classic", "sang")):
            page.get_by_test_id("theme-select").select_option(theme)
            for mid in ("riskOverview", "dq"):
                _prepare_module(page, mid)
                if mid == "riskOverview":
                    page.wait_for_selector('[data-testid="risk-alerts-grid"] .ag-row')
                else:
                    page.wait_for_selector("[data-testid='dq-by-type'] tbody td.uc-num")
                page.wait_for_timeout(900)
                if mid == "riskOverview":
                    # Native scrollbars inside grids must follow the theme.
                    scheme = page.locator(
                        '[data-testid="risk-alerts-grid"] .ag-body-viewport'
                    ).evaluate("(el) => getComputedStyle(el).colorScheme")
                    if scheme != ("dark" if theme == "desk" else "light"):
                        problems.append(f"{tag}: grid scrollbar colour scheme {scheme!r}")
                    for grid in ("risk-alerts-grid", "risk-limits-grid", "risk-rejects-grid"):
                        problems += [f"{tag} {grid}: {x}" for x in page.evaluate(_GRID_FIT, grid)]
                name = "risk" if mid == "riskOverview" else mid
                page.screenshot(path=str(screenshot_dir / f"b3b-{tag}-{name}-1146.png"))
        browser.close()
    assert not problems, "\n".join(dict.fromkeys(problems))
