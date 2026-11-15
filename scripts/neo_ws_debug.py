#!/usr/bin/env python3
"""Debug NEO market WebSocket auth. Run on EC2 (whitelisted IP). Market data only.

    uv run --with httpx --with websockets python3 neo_ws_debug.py
Tries several handshake variants, waits longer, prints every frame (secrets redacted) and close codes.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time

import httpx
import websockets

AUTH_URL = os.getenv("NEO_AUTH_URL", "https://external.vpbanks.com.vn/auth/token")
URL = "wss://neoapi.vpbanks.com.vn/stock-stream/broker"


def red(s: str) -> str:
    s = re.sub(r"eyJ[\w-]+\.[\w-]+\.[\w-]+", "<JWT>", s)
    return re.sub(r"/(order|asset|account)/[\w-]+", r"/\1/<ACCOUNT>", s)


def login() -> str:
    r = httpx.post(AUTH_URL, json={"username": os.environ["NEO_USERNAME"], "password": os.environ["NEO_PASSWORD"]}, timeout=15)
    b = r.json()
    assert b.get("status") == 1, f"login failed: {b.get('code')} {b.get('message')}"
    return b["data"]["access_token"]


async def variant(name: str, token: str, headers: dict, auth_payload, listen: int = 25):
    print(f"\n=== {name} ===")
    kw = {"open_timeout": 15, "ping_interval": 20}
    try:
        try:
            ws_cm = websockets.connect(URL, additional_headers=headers, **kw)
        except TypeError:  # older websockets
            ws_cm = websockets.connect(URL, extra_headers=headers, **kw)
        async with ws_cm as ws:
            print("connected; subprotocol:", ws.subprotocol)
            if auth_payload is not None:
                await ws.send(auth_payload if isinstance(auth_payload, str) else json.dumps(auth_payload))
                print("sent auth")
            t0 = time.monotonic()
            subscribed = False
            while time.monotonic() - t0 < listen:
                if not subscribed and time.monotonic() - t0 > 8:
                    await ws.send(json.dumps({"type": "sub", "channel": "marketSession", "listId": ["HOSE", "FU"]}))
                    await ws.send(json.dumps({"type": "sub", "channel": "stockInfo", "listId": ["FPT"]}))
                    print("sent sub (without waiting for auth reply)")
                    subscribed = True
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=2)
                    print(f"[{time.monotonic()-t0:5.1f}s] FRAME:", red(str(msg))[:600])
                except asyncio.TimeoutError:
                    continue
            print("no more frames; closing")
    except websockets.exceptions.ConnectionClosed as e:
        print("CLOSED by server:", getattr(e, "rcvd", None) or e)
    except Exception as e:  # noqa: BLE001
        print("ERROR:", type(e).__name__, red(str(e))[:400])


async def main():
    token = login()
    dev = {"x-device": os.getenv("NEO_DEVICE_ID", "undercurrent-probe"), "x-devicetype": "Chrome"}
    origin = {"Origin": "https://neoinvest.vpbanks.com.vn"}
    auth = {"action": "auth", "data": token}
    await variant("A: plain, JSON auth", token, {}, auth)
    await variant("B: + Authorization/x-device headers", token, {"Authorization": f"Bearer {token}", **dev}, auth)
    await variant("C: + Origin + headers", token, {"Authorization": f"Bearer {token}", **dev, **origin}, auth)
    await variant("D: headers only, no auth message", token, {"Authorization": f"Bearer {token}", **dev, **origin}, None)


if __name__ == "__main__":
    asyncio.run(main())
