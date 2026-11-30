#!/usr/bin/env python3
"""Request every public GET endpoint for every locked day. Standard library only.

Called by prewarm.sh after a restore. It warms the database's memory and fills the cache
of the Cloudflare location that serves this machine (other locations fill on first use).
Two sets of requests, each URL once: samples that cover every endpoint, and each screen's
default view (what the web app asks for when a screen is first opened), found by applying
the screens' own selection rules to the answers.

URLs are written as the web app writes them, because a cache keys on the exact URL, and on
the Origin header: pass the web app's origin so browsers get the same entries.

Requests run one at a time, so the instance is never loaded in parallel. A 429 is waited
out as the API asks. The report prints paths, never the hostname.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

# The web app's defaults: the ticket's symbol, the symbol the foreign screen opens with,
# and the shared slot.
SYMBOLS = ("VIC", "SSI")
SLOTS = ("10:30",)
PORTFOLIO = "sim_default"
# Fixed in the web app: the sidebar badges' slot, and the order the landing page shows.
NAV_SLOT = "10:30"
SHOWCASE_ORDER = "42"
MAX_FILL_PAGES = 50
MAX_RATE_WAITS = 5
MAX_WAIT_SEC = 60.0


class Run:
    """Sends the requests and keeps what the report needs."""

    def __init__(
        self, base: str, origin: str | None, sleep: Callable[[float], None]
    ) -> None:
        self.base, self.origin, self.sleep = base.rstrip("/"), origin, sleep
        self.times: list[float] = []
        self.failures: list[str] = []
        self.skipped: list[str] = []
        self.cache: Counter[str] = Counter()
        self.edge: Counter[str] = Counter()
        self.rate_waits = 0
        self.requested: set[str] = set()
        self.slowest = ("", 0.0)

    def _send(self, path: str) -> tuple[int, Any, bytes]:
        req = urllib.request.Request(self.base + path)
        req.add_header("User-Agent", "uc-prewarm")
        req.add_header("Accept", "application/json")
        if self.origin:
            req.add_header("Origin", self.origin)
        try:
            with urllib.request.urlopen(req, timeout=90) as res:
                return res.status, res.headers, res.read()
        except urllib.error.HTTPError as err:
            return err.code, err.headers, err.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            return 0, {}, b""

    def get(self, path: str) -> Any:
        """``data`` of ``body(path)``."""
        body = self.body(path)
        return None if body is None else body.get("data")

    def body(self, path: str) -> dict[str, Any] | None:
        """One GET. The JSON of a 200 answer; None otherwise, or if already requested."""
        if path in self.requested:
            return None
        self.requested.add(path)
        for attempt in range(MAX_RATE_WAITS + 1):
            started = time.perf_counter()
            status, headers, body = self._send(path)
            elapsed = (time.perf_counter() - started) * 1000
            if status != 429 or attempt == MAX_RATE_WAITS:
                break
            self.rate_waits += 1
            self.sleep(min(MAX_WAIT_SEC, float(headers.get("Retry-After") or 1)))
        self.times.append(elapsed)
        if elapsed > self.slowest[1]:
            self.slowest = (path, elapsed)
        if status != 200:
            self.failures.append(f"{status} {path}")
            return None
        control = str(headers.get("Cache-Control") or "")
        self.cache["cacheable" if control.startswith("public") else "no-store"] += 1
        if headers.get("CF-Cache-Status"):
            self.edge[str(headers.get("CF-Cache-Status"))] += 1
        try:
            payload = json.loads(body)
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            self.failures.append(f"200 but not the API's JSON: {path}")
            return None
        return payload


def locked_days(lock_file: Path) -> list[str]:
    lock = json.loads(lock_file.read_text(encoding="utf-8"))
    return sorted(k for k in lock if re.fullmatch(r"\d{4}-\d{2}-\d{2}", k))


def _rows(data: Any, *keys: str) -> list[dict[str, Any]]:
    """The first non-empty list among ``data[key]``, or ``data`` itself if it is a list."""
    candidates = [data.get(k) for k in keys] if isinstance(data, dict) else [data]
    for rows in candidates:
        if isinstance(rows, list) and rows:
            return [r for r in rows if isinstance(r, dict)]
    return []


def _blotter_order(orders: list[dict[str, Any]]) -> str | None:
    """BlotterPanel: not CANCELLED, FILLED before others, then the highest id."""
    ranked = [
        (str(o.get("status") or "").upper() == "FILLED", int(o["order_id"]))
        for o in orders
        if o.get("order_id") is not None
        and str(o.get("status") or "").upper() != "CANCELLED"
    ]
    return str(max(ranked)[1]) if ranked else None


def _blotter_view(run: Run, order: str) -> None:
    run.get(f"/v1/sim/orders/{order}")
    cursor = ""
    for _ in range(MAX_FILL_PAGES):
        page = run.body(f"/v1/sim/orders/{order}/fills?limit=500{cursor}")
        following = (page or {}).get("next_cursor")
        if not following:
            break
        cursor = f"&cursor={quote(str(following), safe='')}"


def _book_view(run: Run, day: str, slot: str) -> None:
    """BookPanel: its own day request, then the symbol and the event it selects."""
    data = run.get(
        f"/v1/book/{day}?at={quote(slot, safe='')}&kinds=PULL%2CREPRICE&whole_day=true"
    )
    ranking, events = _rows(data, "ranking"), _rows(data, "events")
    symbol = (ranking[0].get("symbol") if ranking else None) or (
        events[0].get("symbol") if events else None
    )
    if symbol:
        sym = quote(str(symbol), safe="")
        run.get(f"/v1/book/{day}/timeline?symbol={sym}")
        run.get(f"/v1/book/{day}/terrain?symbol={sym}")
    with_id = [e for e in events if int(e.get("event_id") or 0) > 0]
    pulls = [e for e in with_id if str(e.get("kind") or "").upper() == "PULL"]
    if with_id:
        run.get(f"/v1/book/events/{(pulls or with_id)[0]['event_id']}")


def _foreign_view(run: Run, day: str, ranking_data: Any) -> None:
    """ForeignPanel: the series of SSI where it is ranked, else of the first row."""
    rows = _rows(ranking_data, "ranking", "rows")
    ssi = [r for r in rows if str(r.get("symbol") or "").upper() == "SSI"]
    symbol = (ssi or rows or [{}])[0].get("symbol")
    if symbol:
        run.get(f"/v1/foreign/{day}/{quote(str(symbol), safe='')}?limit=500")


def _first(data: Any, key: str, field: str) -> str | None:
    """``field`` of the first row of ``data`` (or of ``data[key]``)."""
    rows = data.get(key) if isinstance(data, dict) else data
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        value = rows[0].get(field)
        return None if value is None else quote(str(value), safe="")
    return None


def _global_paths(run: Run) -> None:
    examples = run.get("/v1/method/examples")
    example = (examples or {}).get("foreign_accum") or {}
    if example.get("session_date") and example.get("symbol"):  # landing page chart
        day, sym = (quote(str(example[k]), safe="") for k in ("session_date", "symbol"))
        run.get(f"/v1/foreign/{day}/{sym}")
    for path in (
        "/v1/health",
        "/v1/landing",
        "/v1/symbols",
        "/v1/portfolios",
        "/v1/calendar",
        "/v1/sessions",
        "/v1/sessions?limit=30",
        "/v1/sim/orders?limit=100",
    ):
        run.get(path)
    orders = _rows(run.get("/v1/sim/orders"), "items")
    if any(str(o.get("order_id")) == SHOWCASE_ORDER for o in orders):
        run.get(f"/v1/orders/{SHOWCASE_ORDER}/lifecycle")
    default_order = _blotter_order(orders)
    if default_order is not None:
        _blotter_view(run, default_order)
    order = _first(orders, "items", "order_id")
    if order is None:
        run.skipped.append("order endpoints: no simulated order listed")
    else:
        run.get(f"/v1/sim/orders/{order}")
        run.get(f"/v1/sim/orders/{order}/fills?limit=500")
        run.get(f"/v1/orders/{order}/lifecycle")
    batch = _first(run.get("/v1/batch-eval"), "runs", "run_id")
    if batch is None:
        run.skipped.append("/v1/batch-eval/{run_id}: no batch run listed")
    else:
        run.get(f"/v1/batch-eval/{batch}")


def _day_paths(run: Run, day: str, symbols: list[str], slots: list[str]) -> None:
    run.get(f"/v1/dq/{day}")
    run.get(f"/v1/foreign/{day}?at={NAV_SLOT}")
    run.get(f"/v1/book/{day}?at={NAV_SLOT}")
    event = None
    for slot in slots:
        at = quote(slot, safe="")
        run.get(f"/v1/context?session_date={day}&at={at}")
        run.get(f"/v1/market/{day}?at={at}")
        run.get(f"/v1/market/{day}/intraday?at={at}")
        _foreign_view(run, day, run.get(f"/v1/foreign/{day}?at={at}"))
        _book_view(run, day, slot)
        book = run.get(f"/v1/book/{day}?at={at}")
        event = event or _first(book, "events", "event_id")
        run.get(f"/v1/portfolio/{PORTFOLIO}?date={day}&at={at}")
        run.get(f"/v1/portfolio/{PORTFOLIO}/analysis?date={day}&at={at}")
        run.get(f"/v1/risk/overview?date={day}&at={at}")
    if event is None:
        run.skipped.append(f"event sample: no book event listed on {day} at the slot")
    else:
        run.get(f"/v1/book/events/{event}")
    for symbol in symbols:
        sym = quote(symbol, safe="")
        run.get(f"/v1/bars/{day}/{sym}")
        run.get(f"/v1/foreign/{day}/{sym}")
        run.get(f"/v1/foreign/{day}/{sym}?limit=500")
        run.get(f"/v1/book/{day}/timeline?symbol={sym}")
        run.get(f"/v1/book/{day}/terrain?symbol={sym}")
        for slot in slots:
            as_of = quote(f"{day}T{slot}:00+07:00", safe="")
            run.get(f"/v1/pretrade/context?symbol={sym}&as_of={as_of}&portfolio={PORTFOLIO}")
            run.get(f"/v1/pretrade/cost-curve?symbol={sym}&side=BUY&as_of={as_of}&rho=0.10")
            run.get(f"/v1/pretrade/cost-surface?symbol={sym}&side=BUY&as_of={as_of}")


def _percentile(ordered: list[float], share: float) -> float:
    """Nearest-rank percentile of a sorted, non-empty list."""
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def _report(run: Run, days: list[str], out: Callable[[str], None]) -> None:
    ordered = sorted(run.times)
    out(f"locked days: {len(days)} ({days[0]} to {days[-1]})")
    out(f"requests: {len(ordered)}  rate-limit waits: {run.rate_waits}")
    out(
        f"time ms: p50 {_percentile(ordered, 0.5):.0f}  "
        f"p95 {_percentile(ordered, 0.95):.0f}  max {ordered[-1]:.0f}"
    )
    out(f"slowest: {run.slowest[0]}")
    out(f"200 answers cacheable: {run.cache['cacheable']}  no-store: {run.cache['no-store']}")
    for status, count in sorted(run.edge.items()):
        out(f"cf-cache-status: {status} {count}")
    for line in run.skipped:
        out(f"skipped {line}")
    out(f"non-200: {len(run.failures)}")
    for line in run.failures:
        out(f"  {line}")


def prewarm(
    base: str,
    days: list[str],
    *,
    symbols: list[str],
    slots: list[str],
    origin: str | None,
    out: Callable[[str], None] = print,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Run all requests and print the report. 0 only if every one answered 200."""
    run = Run(base, origin, sleep)
    mode = run.get("/v1/mode")
    if not (isinstance(mode, dict) and mode.get("public_readonly") is True):
        out("error: GET /v1/mode did not report the public API; nothing else was requested")
        for line in run.failures:
            out(f"  {line}")
        return 1
    _global_paths(run)
    for day in days:
        _day_paths(run, day, symbols, slots)
    _report(run, days, out)
    return 1 if run.failures else 0


def main() -> int:
    default_lock = Path(__file__).resolve().parents[2] / "docs" / "locks" / "hashes_lock.json"
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--symbols", default=",".join(SYMBOLS))
    ap.add_argument("--slots", default=",".join(SLOTS), help="HH:MM, comma-separated")
    args = ap.parse_args()
    host = os.environ.get("UC_PUBLIC_HOST", "")
    if not re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}", host):
        print("error: set UC_PUBLIC_HOST to the public API hostname (no scheme)", file=sys.stderr)
        return 2
    lock_file = Path(os.environ.get("UC_LOCK_FILE") or default_lock)
    try:
        days = locked_days(lock_file)
    except (OSError, ValueError):
        days = []
    if not days:
        print("error: no locked days; set UC_LOCK_FILE to hashes_lock.json", file=sys.stderr)
        return 2
    origin = os.environ.get("UC_WEB_ORIGIN", "").rstrip("/") or None
    if origin is None:
        print("note: UC_WEB_ORIGIN is not set, so browsers will not share these cache entries")
    return prewarm(
        f"https://{host}",
        days,
        symbols=[s for s in args.symbols.upper().split(",") if s],
        slots=[s for s in args.slots.split(",") if s],
        origin=origin,
    )


if __name__ == "__main__":
    sys.exit(main())
