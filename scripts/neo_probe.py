#!/usr/bin/env python3
"""NEO API probe — run ONCE on the whitelisted EC2 host to answer the open questions in docs/NEO_FIELDS.md.

Market data only. Never calls trading/order/account/asset endpoints.

Usage (on EC2):
    pip install httpx websockets            # or: uv run --with httpx --with websockets python scripts/neo_probe.py
    export NEO_USERNAME=...                 # số lưu ký  (never commit)
    export NEO_PASSWORD=...                 # (never commit)
    python scripts/neo_probe.py --seconds 120 --out tests/fixtures/neo
Best run during continuous trading (09:15–11:30 or 13:00–14:30 local time) so the stream is busy.
Outputs scrubbed fixtures + probe_report.md. Review them before copying anywhere.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import re
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import httpx
import websockets

AUTH_URL = os.getenv("NEO_AUTH_URL", "https://external.vpbanks.com.vn/auth/token")
REST_BASE = os.getenv("NEO_BASE_URL", "https://neoapi.vpbanks.com.vn/neo-api")
WS_HOST = os.getenv("NEO_WS_HOST", "neoapi.vpbanks.com.vn")
WS_PATH = "/stock-stream/broker"
HEADERS_DEVICE = {"x-device": os.getenv("NEO_DEVICE_ID", "undercurrent-probe"), "x-devicetype": "Chrome"}
FORBIDDEN = re.compile(r"/(trading|order|orders|asset|account)", re.I)
SECRET_KEYS = {"access_token", "refresh_token", "flex_token", "username", "password", "connectionId"}
MIN_INTERVAL = 0.25  # ≤ 4 requests/second (NEO limit 5)


def scrub(obj):
    """Recursively redact secrets and account numbers."""
    if isinstance(obj, dict):
        return {k: ("<REDACTED>" if k in SECRET_KEYS else scrub(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub(v) for v in obj]
    if isinstance(obj, str):
        obj = re.sub(r"eyJ[\w-]+\.[\w-]+\.[\w-]+", "<JWT>", obj)
        obj = re.sub(r"/(order|asset|account)/[\w-]+", r"/\1/<ACCOUNT>", obj)
    return obj


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class Rest:
    def __init__(self, token: str):
        self.c = httpx.Client(timeout=15, headers={"Authorization": f"Bearer {token}", **HEADERS_DEVICE})
        self.last = 0.0

    def get(self, path: str, **params):
        assert not FORBIDDEN.search(path), f"refusing non-market endpoint {path}"
        wait = MIN_INTERVAL - (time.monotonic() - self.last)
        if wait > 0:
            time.sleep(wait)
        self.last = time.monotonic()
        r = self.c.get(f"{REST_BASE}{path}", params=params)
        return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text[:500])


def login() -> tuple[str, dict]:
    user, pwd = os.environ["NEO_USERNAME"], os.environ["NEO_PASSWORD"]
    r = httpx.post(AUTH_URL, json={"username": user, "password": pwd}, timeout=15)
    body = r.json()
    if body.get("status") != 1:
        raise SystemExit(f"login failed: HTTP {r.status_code} code={body.get('code')} msg={body.get('message')}")
    return body["data"]["access_token"], body


def zz(data: bytes, pos: int) -> tuple[int, int]:
    """Read an Avro zigzag varint."""
    shift = result = 0
    while True:
        b = data[pos]; pos += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            break
        shift += 7
    return (result >> 1) ^ -(result & 1), pos


def avro_preview(data: bytes) -> dict:
    """Best-effort token view of an Avro record (unions of null|string|long). Doubles show as raw bytes."""
    try:
        type_id, pos = zz(data, 0)
        toks: list = []
        while pos < len(data) and len(toks) < 120:
            b = data[pos]
            if b == 0x00:
                toks.append(None); pos += 1; continue
            if b == 0x02:  # union branch 1 (value present)
                pos += 1
            ln, p2 = zz(data, pos)
            chunk = data[p2:p2 + ln] if 0 < ln < 200 else b""
            if chunk and len(chunk) == ln and all(32 <= c < 127 for c in chunk):
                toks.append(chunk.decode()); pos = p2 + ln
            else:
                toks.append(ln); pos = p2
        return {"type_id": type_id, "tokens": toks}
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}


async def ws_session(token, subs, seconds, out, report):
    """NEO market stream: JWT in the handshake header (no auth message); frames are binary Avro."""
    url = f"wss://{WS_HOST}{WS_PATH}"
    headers = {"Authorization": f"Bearer {token}", **HEADERS_DEVICE, "Origin": "https://neoinvest.vpbanks.com.vn"}
    try:
        try:
            cm = websockets.connect(url, additional_headers=headers, open_timeout=15, ping_interval=20, max_size=None)
        except TypeError:
            cm = websockets.connect(url, extra_headers=headers, open_timeout=15, ping_interval=20, max_size=None)
        async with cm as ws:
            report["ws_url_ok"] = url
            report["ws_auth_status"] = "header-auth"
            for s in subs:
                await ws.send(json.dumps(s))
                await asyncio.sleep(0.3)
            files: dict[str, object] = {}
            deadline = time.monotonic() + seconds
            seq = 0
            while time.monotonic() < deadline:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=max(0.1, deadline - time.monotonic()))
                except asyncio.TimeoutError:
                    break
                seq += 1
                recv = now_iso()
                if isinstance(raw, (bytes, bytearray)):
                    prev = avro_preview(bytes(raw))
                    topic = f"type{prev.get('type_id', 'X')}"
                    rec = {"recv_ts": recv, "seq": seq, "b64": base64.b64encode(raw).decode(), "preview": prev}
                    analyze_binary(topic, prev, len(raw), report)
                else:
                    try:
                        msg = json.loads(raw)
                    except Exception:
                        msg = {"_unparsed": str(raw)[:500]}
                    topic = "json_" + guess_topic(msg)
                    rec = {"recv_ts": recv, "seq": seq, "payload": scrub(msg)}
                    analyze(topic, msg, report)
                f = files.setdefault(topic, open(out / f"ws_{topic}.jsonl", "w", encoding="utf-8"))
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            for f in files.values():
                f.close()
    except Exception as e:  # noqa: BLE001
        report.setdefault("ws_errors", []).append(f"{url}: {type(e).__name__}: {e}")


def analyze_binary(topic, prev, size, report):
    st = report["topics"].setdefault(topic, {"count": 0, "field_counts": Counter(), "keys": Counter(),
                                            "bidPrice1_types": Counter(), "ts_like_keys": set(), "symbols": Counter(),
                                            "sizes": Counter(), "examples": []})
    st["count"] += 1
    st.setdefault("sizes", Counter())[size] += 1
    toks = prev.get("tokens", [])
    st["field_counts"][len(toks)] += 1
    strs = [t for t in toks if isinstance(t, str)]
    if strs:
        st["symbols"][strs[0]] += 1
    st["ts_like_keys"].update(t for t in strs if re.match(r"^\d{4}-\d{2}-\d{2}T|^\d{2}:\d{2}:\d{2}", t))
    if len(st.setdefault("examples", [])) < 3:
        st["examples"].append(toks[:60])


def guess_topic(msg) -> str:
    if not isinstance(msg, dict):
        return "other"
    for k in ("channel", "type", "topic", "messageType"):
        if isinstance(msg.get(k), str) and msg[k] not in ("auth",):
            return re.sub(r"\W", "_", msg[k])[:30]
    d = msg.get("data", msg)
    if isinstance(d, dict):
        if "symbol" in d and "bidVol1" in d:
            return "stockInfo"
        if "rawMarketStatus" in d:
            return "marketSession"
        if "volume" in d and "indexCode" in d and "advances" not in d:
            return "marketVolume"
        if "indexCode" in d:
            return "marketInfo"
    return "other"


def analyze(topic, msg, report):
    st = report["topics"].setdefault(topic, {"count": 0, "field_counts": Counter(), "keys": Counter(),
                                            "bidPrice1_types": Counter(), "ts_like_keys": set(), "symbols": Counter()})
    st["count"] += 1
    d = msg.get("data", msg) if isinstance(msg, dict) else {}
    items = d if isinstance(d, list) else [d]
    for it in items:
        if not isinstance(it, dict):
            continue
        st["field_counts"][len(it)] += 1
        st["keys"].update(it.keys())
        if "bidPrice1" in it:
            st["bidPrice1_types"][type(it["bidPrice1"]).__name__ + (":" + it["bidPrice1"] if isinstance(it["bidPrice1"], str) and not re.match(r"^[\d.]+$", it["bidPrice1"]) else "")] += 1
        if "symbol" in it:
            st["symbols"][it["symbol"]] += 1
        st["ts_like_keys"].update(k for k in it if re.search(r"time|date|ts", k, re.I))


def write_report(out: Path, report: dict, rest_results: dict):
    lines = [f"# NEO probe report — {now_iso()}", "", "## REST"]
    for name, (code, summary) in rest_results.items():
        lines.append(f"- `{name}` → HTTP {code}; {summary}")
    lines += ["", "## WebSocket", f"- URL that worked: `{report.get('ws_url_ok')}`",
              f"- auth status: {report.get('ws_auth_status')}", f"- errors: {report.get('ws_errors', [])}", ""]
    for topic, st in report["topics"].items():
        lines += [f"### {topic}", f"- messages: {st['count']}",
                  f"- fields per item (count → n msgs): {dict(st['field_counts'])}  ← many distinct sizes ⇒ PARTIAL updates",
                  f"- timestamp-like keys: {sorted(st['ts_like_keys']) or 'NONE'}",
                  f"- bidPrice1 types: {dict(st['bidPrice1_types'])}",
                  f"- symbols seen: {dict(st['symbols'].most_common(40))}",
                  f"- all keys: {sorted(st['keys'])}",
                  f"- frame sizes: {dict(st.get('sizes', {}))}",
                  f"- example token views: {st.get('examples', [])}", ""]
    (out / "probe_report.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=120)
    ap.add_argument("--out", default="tests/fixtures/neo")
    ap.add_argument("--symbols", default="FPT,HPG,VCB")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    token, auth_body = login()
    (out / "auth_ok.json").write_text(json.dumps(scrub(auth_body), ensure_ascii=False, indent=2))
    rest = Rest(token)
    rest_results = {}
    calls = {
        "stock_detail_by_index_vn30": ("/stock/stockDetailByIndex", {"indexCode": "VN30", "pageNo": 1, "pageSize": 1000}),
        "stock_detail_3": ("/stock/stockDetail", {"symbols": args.symbols, "stockType": "ST"}),
        "fu_stock_detail": ("/stock/fuStockDetail", {"stockType": "FUVN30"}),
        "market_status": ("/market/marketStatus", {"marketCode": "ALL"}),
        "intraday_vn30": ("/market/intradayMarketIndex", {"indexCode": "VN30"}),
    }
    vn30, fut = [], []
    for name, (path, params) in calls.items():
        code, body = rest.get(path, **params)
        (out / f"{name}.json").write_text(json.dumps(scrub(body), ensure_ascii=False, indent=2))
        content = body.get("data", {}) if isinstance(body, dict) else {}
        content = content.get("content", content) if isinstance(content, dict) else content
        n = len(content) if isinstance(content, list) else "-"
        rest_results[name] = (code, f"code={body.get('code') if isinstance(body, dict) else '?'} items={n}")
        if name == "stock_detail_by_index_vn30" and isinstance(content, list):
            vn30 = [c["symbol"] for c in content if "symbol" in c]
        if name == "fu_stock_detail" and isinstance(content, list):
            fut = sorted((c for c in content if c.get("symbol")), key=lambda c: c.get("lastTradingDate", "")[6:] + c.get("lastTradingDate", "")[3:5] + c.get("lastTradingDate", "")[:2])
            fut = [c["symbol"] for c in fut]
    rest_results["vn30_universe"] = (200, f"{len(vn30)} symbols: {','.join(vn30)}")
    rest_results["futures"] = (200, f"{fut}")

    sym3 = args.symbols.split(",")
    subs = [
        {"type": "sub", "channel": "stockInfo", "listId": sym3},
        {"type": "sub", "channel": "marketInfo", "listId": ["VNINDEX", "VN30"]},
        {"type": "sub", "channel": "marketSession", "listId": ["HOSE", "HNX", "FU"]},
        {"type": "sub", "channel": "marketVolume", "listId": ["VN30"]},
    ]
    if vn30:  # does one message accept all 30 symbols? (compare symbols seen in report)
        subs.append({"type": "sub", "channel": "stockInfo", "listId": [s for s in vn30 if s not in sym3]})
    if fut:   # are futures delivered through stockInfo?
        subs.append({"type": "sub", "channel": "stockInfo", "listId": fut[:1]})
    report: dict = {"topics": {}}
    asyncio.run(ws_session(token, subs, args.seconds, out, report))
    write_report(out, report, rest_results)
    print(f"done → {out}/probe_report.md (review fixtures before sharing; secrets are redacted)")


if __name__ == "__main__":
    main()
