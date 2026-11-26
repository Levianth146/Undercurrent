"""Vi UI text at 2026-11-19 14:25 must not contain denylist English/raw tokens.

Except content under Method «Chi tiết kỹ thuật» (not fetched here — API only).
"""

from __future__ import annotations

import re

import pytest

SLOTS = (("2026-11-19", "14:25"), ("2026-11-25", "10:30"))

# BID/ASK as book sides — ticker **BID** stripped before match.
DENY = re.compile(
    r"\b(?:PULL|REPRICE|BID|ASK|FILLED|CANCELLED|BUY|SELL|warmup|DEGRADED|"
    r"qty|pretrade|blotter|fills|impact|Wall|placed|"
    r"INFO|WARN|ALERT|REJECT|PASS|no_trade|ROOM_TIGHT|"
    r"Heatmap|REPLAY|LIVE|TCA|seed|Bias|coverage)\b",
    re.I,
)
UNDERSCORE_WORD = re.compile(r"\b[A-Za-z]+_[A-Za-z0-9_]+\b")


# HOSE names that collide with denylist tokens (side BID ≠ ticker BID).
_TICKERS = {
    "ACB",
    "BID",
    "BVH",
    "CTG",
    "FPT",
    "GAS",
    "GVR",
    "HDB",
    "HPG",
    "MBB",
    "MSN",
    "MWG",
    "PLX",
    "SAB",
    "SHB",
    "SSB",
    "SSI",
    "STB",
    "TCB",
    "TPB",
    "VCB",
    "VHM",
    "VIB",
    "VIC",
    "VJC",
    "VNM",
    "VPB",
    "VRE",
    "LPB",
}


def _scrub_tickers(text: str) -> str:
    t = re.sub(r"\*\*[A-Z0-9.]{2,12}\*\*", " ", text)
    for sym in _TICKERS:
        t = re.sub(rf"\b{sym}\b", " ", t)
    return t


def _collect_vi(obj: object, out: list[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            ks = str(k).lower()
            if ks.endswith("_en") or ks == "en":
                continue
            if (
                ks.endswith("_vi")
                or ks == "vi"
                or "conclusion" in ks
                or "evidence" in ks
                or "caveat" in ks
            ):
                if isinstance(v, str) and v.strip():
                    out.append(v)
            _collect_vi(v, out)
    elif isinstance(obj, list):
        for x in obj:
            _collect_vi(x, out)


@pytest.mark.asyncio
@pytest.mark.parametrize(("date", "slot"), SLOTS)
async def test_vi_denylist_modules_slots(api_client, date: str, slot: str) -> None:
    paths = [
        f"/v1/foreign/{date}",
        f"/v1/book/{date}",
        f"/v1/portfolio/sim_default/analysis?date={date}&at={slot}",
        "/v1/sim/orders",
    ]
    blobs: list[str] = []
    for path in paths:
        params = {"at": slot} if "analysis" not in path and "sim/orders" not in path else None
        r = await api_client.get(path, params=params)
        assert r.status_code == 200, f"{path}: {r.status_code} {r.text[:200]}"
        _collect_vi(r.json(), blobs)

    for path in (f"/v1/alerts?date={date}", "/v1/overview"):
        r = await api_client.get(path, params={"at": slot})
        if r.status_code == 200:
            _collect_vi(r.json(), blobs)

    assert len(blobs) >= 3, f"{date} {slot}: expected vi insight text, got {len(blobs)}"
    hits: list[str] = []
    for text in blobs:
        scrubbed = _scrub_tickers(text)
        if DENY.search(scrubbed) or UNDERSCORE_WORD.search(scrubbed):
            hits.append(text[:200])
    assert hits == [], f"{date} {slot} denylist hits:\n" + "\n---\n".join(hits[:20])
