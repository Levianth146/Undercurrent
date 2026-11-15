#!/usr/bin/env python3
"""Print ssi-sdk market_data methods/signatures only — no auth, no network, no secrets.

Usage (laptop with [ssi] installed):
  uv run --extra ssi python scripts/ssi_sdk_introspect.py

Paste the output so F013 can wire index history + VN30 constituents to real names.
"""

from __future__ import annotations

import inspect
import sys


def main() -> int:
    try:
        import ssi_sdk  # noqa: F401
        from ssi_sdk import Auth, Data  # type: ignore[attr-defined]
        from ssi_sdk.config import Config  # type: ignore[attr-defined]
    except ImportError as exc:
        print(f"ssi_sdk not installed: {exc}", file=sys.stderr)
        print("Install with: uv sync --extra ssi", file=sys.stderr)
        return 1

    # Unauthenticated skeleton — do not call network methods.
    cfg = Config(client_id="", api_key="", api_secret="", private_key="")
    auth = Auth(cfg)
    data = Data(auth)
    md = getattr(data, "market_data", None)
    print("=== type(Data.market_data) ===")
    print(type(md))
    print()
    print("=== dir(market_data) public ===")
    names = sorted(n for n in dir(md) if not n.startswith("_"))
    for n in names:
        print(n)
    print()
    print("=== signatures (inspect) ===")
    for n in names:
        attr = getattr(md, n)
        if not callable(attr):
            continue
        try:
            sig = inspect.signature(attr)
        except (TypeError, ValueError):
            sig = "(?)"
        print(f"{n}{sig}")
    print()
    print("=== hint: look for historical / index / securities_info / components ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
