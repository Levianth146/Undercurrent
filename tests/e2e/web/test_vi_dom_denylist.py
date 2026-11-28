"""Full rendered DOM denylist — every module at 19/11 14:25 and 25/11 10:30."""

from __future__ import annotations

import re

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import app_url, goto_app
from tests.e2e.web.test_layout_fill import MODULES, _prepare_module

DENY = re.compile(
    r"\b(?:PULL|REPRICE|BID|ASK|FILLED|CANCELLED|BUY|SELL|warmup|DEGRADED|"
    r"qty|pretrade|blotter|fills|impact|Wall|placed|"
    r"INFO|WARN|ALERT|REJECT|PASS|no_trade|ROOM_TIGHT|"
    r"Heatmap|REPLAY|LIVE|TCA|seed|Bias|coverage|Histogram|batch_accuracy|"
    r"Front|Back|Risk|Ops|Slot|cfg|Ingest|batch|Module|Classic|Desk|Engine|"
    r"Pipeline|Stage|Fingerprint|Lock|Hash|config_hash|MODULE_LOGIC\w*|bars_hash|"
    r"feed|token|net|baseline|bronze|silver|demo|radar|ticks?|bars?)\b",
    re.I,
)

# HOSE tickers that collide with denylist tokens
_TICKERS = {
    "ACB", "BID", "BVH", "CTG", "FPT", "GAS", "GVR", "HDB", "HPG", "MBB", "MSN",
    "MWG", "PLX", "SAB", "SHB", "SSB", "SSI", "STB", "TCB", "TPB", "VCB", "VHM",
    "VIB", "VIC", "VJC", "VNM", "VPB", "VRE", "LPB", "TCX", "BSR", "MCH",
}

SLOTS = (("2026-11-19", "14:25"), ("2026-11-25", "10:30"))

# Text drawn on canvas is invisible to the DOM: read it from each chart's resolved option.
# Every ECharts root must be registered (registerChart), or the scan would silently skip it.
_CHART_STRINGS_JS = """() => {
  const out = [];
  for (const el of document.querySelectorAll('[_echarts_instance_]')) {
    const chart = el.__ucEcharts;
    if (!chart) {
      const host = el.closest('[data-testid]');
      out.push(`UNREGISTERED ${host ? host.dataset.testid : '?'}`);
      continue;
    }
    if (chart.isDisposed()) continue;
    const opt = chart.getOption();
    const push = (v) => { if (typeof v === 'string' && v) out.push(v); };
    const named = (v) => push(v && typeof v === 'object' ? v.name : v);
    for (const key of ['title', 'xAxis', 'yAxis', 'xAxis3D', 'yAxis3D', 'zAxis3D']) {
      for (const part of opt[key] || []) {
        push(part.name);
        push(part.text);
        (part.data || []).forEach((d) => push(d && typeof d === 'object' ? d.value : d));
      }
    }
    for (const legend of opt.legend || []) (legend.data || []).forEach(named);
    for (const vm of opt.visualMap || []) (vm.text || []).forEach(push);
    for (const series of opt.series || []) {
      push(series.name);
      for (const mark of ['markLine', 'markPoint', 'markArea']) {
        ((series[mark] || {}).data || []).flat().forEach((d) => push(d && d.name));
      }
      (series.data || []).forEach((d) => {
        if (d && typeof d === 'object' && !Array.isArray(d)) push(d.name);
      });
    }
  }
  return [...new Set(out)];
}"""


def _chart_text(page) -> str:
    return "\n".join(page.evaluate(_CHART_STRINGS_JS))


# Method page: English gloss in parentheses at first mention only
_GLOSSES = ("(demo)", "(bar)", "(tick)", "(bronze)", "(silver)", "(console)", "(baseline)")


def _scrub(text: str) -> str:
    t = text
    for g in _GLOSSES:
        t = t.replace(g, " ")
    for sym in _TICKERS:
        t = re.sub(rf"\b{sym}\b", " ", t)
    return t


def _dom_text(page) -> str:
    return page.evaluate(
        """() => {
          const root = document.body;
          if (!root) return '';
          // Visible text only (skips script/style); raw code/JSON blocks are exempt
          let txt = root.innerText || root.textContent || '';
          for (const el of document.querySelectorAll('[data-raw="true"]')) {
            const raw = el.innerText || '';
            if (raw) txt = txt.split(raw).join(' ');
          }
          return txt;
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
                chart_txt = _chart_text(page)
                if "UNREGISTERED" in chart_txt:
                    hits.append(f"{date} {mid}: chart not registered: {chart_txt}")
                cm = DENY.search(_scrub(chart_txt.replace("UNREGISTERED", "")))
                if cm:
                    hits.append(f"{date} {slot} {mid} chart: {cm.group(0)!r}")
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
        for marketing in ("on", "off"):
            page.evaluate("v => localStorage.setItem('uc.marketing', v)", marketing)
            page.goto(app_url(web_base_url, "/"), wait_until="load")
            page.wait_for_selector(f'[data-testid="landing"][data-marketing="{marketing}"]')
            sel = "lp-proof-locks" if marketing == "on" else "lp-plain-pipeline"
            page.wait_for_selector(f'[data-testid="{sel}"] >> text=/\\d/', timeout=20_000)
            page.wait_for_timeout(600)
            txt = _scrub(_dom_text(page))
            m = DENY.search(txt)
            if m:
                i = m.start()
                snippet = txt[max(0, i - 40) : i + 60].replace("\n", " ")
                hits.append(f"landing {marketing}: {m.group(0)!r} …{snippet}…")
        browser.close()
    assert hits == [], "DOM denylist hits:\n" + "\n".join(hits[:30])
