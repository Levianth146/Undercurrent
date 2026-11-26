"""Full rendered DOM denylist — every module at 19/11 14:25 and 25/11 10:30."""

from __future__ import annotations

import re

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app
from tests.e2e.web.test_layout_fill import MODULES, _prepare_module

DENY = re.compile(
    r"\b(?:PULL|REPRICE|BID|ASK|FILLED|CANCELLED|BUY|SELL|warmup|DEGRADED|"
    r"qty|pretrade|blotter|fills|impact|Wall|placed|"
    r"INFO|WARN|ALERT|REJECT|PASS|no_trade|ROOM_TIGHT|"
    r"Heatmap|REPLAY|LIVE|TCA|seed|Bias|coverage|Histogram|batch_accuracy|"
    r"Front|Back|Risk|Ops|Slot|cfg|Ingest|batch|Module|Classic|Desk|Engine|"
    r"Pipeline|Stage|Fingerprint|Lock|Hash|config_hash|MODULE_LOGIC\w*|bars_hash)\b",
    re.I,
)

# HOSE tickers that collide with denylist tokens
_TICKERS = {
    "ACB", "BID", "BVH", "CTG", "FPT", "GAS", "GVR", "HDB", "HPG", "MBB", "MSN",
    "MWG", "PLX", "SAB", "SHB", "SSB", "SSI", "STB", "TCB", "TPB", "VCB", "VHM",
    "VIB", "VIC", "VJC", "VNM", "VPB", "VRE", "LPB", "TCX", "BSR", "MCH",
}

SLOTS = (("2026-11-19", "14:25"), ("2026-11-25", "10:30"))


def _scrub(text: str) -> str:
    t = text
    for sym in _TICKERS:
        t = re.sub(rf"\b{sym}\b", " ", t)
    return t


def _dom_text(page) -> str:
    return page.evaluate(
        """() => {
          const root = document.body;
          if (!root) return '';
          // Visible text only (skips script/style)
          return root.innerText || root.textContent || '';
        }"""
    )


@pytest.mark.e2e_web
def test_vi_full_dom_denylist(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        goto_app(page, web_base_url)
        page.wait_for_selector("text=Undercurrent", timeout=15_000)
        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")

        hits: list[str] = []
        for date, slot in SLOTS:
            page.get_by_test_id("context-date").fill(date)
            page.get_by_test_id("context-slot").select_option(slot)
            page.wait_for_timeout(400)
            for mid in MODULES:
                _prepare_module(page, mid)
                page.wait_for_timeout(300)
                txt = _scrub(_dom_text(page))
                m = DENY.search(txt)
                if m:
                    # context snippet
                    i = m.start()
                    snippet = txt[max(0, i - 40) : i + 60].replace("\n", " ")
                    hits.append(f"{date} {slot} {mid}: {m.group(0)!r} …{snippet}…")
        for oid in ("42", "47"):
            goto_app(page, web_base_url, f"/app/order/{oid}")
            page.wait_for_selector(
                '[data-testid="lifecycle-step-order"][data-status="ok"]', timeout=20_000
            )
            page.wait_for_timeout(800)
            txt = _scrub(_dom_text(page))
            m = DENY.search(txt)
            if m:
                i = m.start()
                snippet = txt[max(0, i - 40) : i + 60].replace("\n", " ")
                hits.append(f"order {oid}: {m.group(0)!r} …{snippet}…")
        browser.close()
    assert hits == [], "DOM denylist hits:\n" + "\n".join(hits[:30])
