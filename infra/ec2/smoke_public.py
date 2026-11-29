#!/usr/bin/env python3
"""Smoke test for the public read-only API. Standard library only.

  python3 smoke_public.py --base-url https://$UC_PUBLIC_HOST --date 2026-11-27 \
      [--unit undercurrent-api] [--collector-health /path/var/collector_health.json]

1. Guards: public mode on, writes 403, Ops routes and docs 404.
2. Load: rounds of 20 parallel reads + 5 pre-trade computes.
3. --unit/--pid: peak resident memory of the API (Linux, run on the API host).
4. --collector-health: msg_per_min before, during and after; it must not drop.
   Only meaningful during a trading session.
Prints a report to copy into docs/DEPLOY.md. Exit 0 only if every check passes.
Sends no writes that could succeed: the write probes are expected to be refused.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

READS = 20
COMPUTES = 5
# msg_per_min moves with the market; below this share of the baseline counts as a drop.
MIN_RATE_SHARE = 0.8


def call(base: str, method: str, path: str, body: dict | None = None) -> tuple[int, float, bytes]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("User-Agent", "uc-smoke")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            status, payload = res.status, res.read()
    except urllib.error.HTTPError as err:
        status, payload = err.code, err.read()
    except (urllib.error.URLError, TimeoutError):
        status, payload = 0, b""
    return status, (time.perf_counter() - started) * 1000, payload


def read_paths(day: str) -> list[str]:
    paths = [
        "/v1/health",
        "/v1/symbols",
        "/v1/sim/orders",
        "/v1/landing",
        f"/v1/dq/{day}",
        f"/v1/market/{day}?at=10:30",
        f"/v1/market/{day}/intraday?at=14:25",
        f"/v1/foreign/{day}?at=10:30",
        f"/v1/book/{day}?at=14:25",
        f"/v1/book/{day}/terrain?symbol=VIC",
        f"/v1/portfolio/sim_default?date={day}&at=10:30",
        f"/v1/risk/overview?date={day}&at=10:30",
    ]
    return (paths * 2)[:READS]


def unit_pids(unit: str) -> list[int]:
    procs = Path(f"/sys/fs/cgroup/system.slice/{unit}.service/cgroup.procs")
    return [int(p) for p in procs.read_text().split()]


def rss_mb(pids: list[int]) -> float:
    total = 0
    for pid in pids:
        try:
            status = Path(f"/proc/{pid}/status").read_text()
        except OSError:
            continue
        total += sum(int(ln.split()[1]) for ln in status.splitlines() if ln.startswith("VmRSS:"))
    return total / 1024


def msg_per_min(path: str) -> float | None:
    try:
        return float(json.loads(Path(path).read_text())["msg_per_min"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


class Sampler(threading.Thread):
    """Samples ``read()`` until stopped."""

    def __init__(self, read, every: float) -> None:
        super().__init__(daemon=True)
        self._read, self._every, self._halt = read, every, threading.Event()
        self.values: list[float] = []

    def run(self) -> None:
        while not self._halt.is_set():
            value = self._read()
            if value is not None:
                self.values.append(value)
            self._halt.wait(self._every)

    def stop(self) -> list[float]:
        self._halt.set()
        self.join()
        return self.values


def sample_for(path: str, seconds: float) -> list[float]:
    sampler = Sampler(lambda: msg_per_min(path), 5.0)
    sampler.start()
    time.sleep(seconds)
    return sampler.stop()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base-url", required=True, help="API origin, without /v1")
    ap.add_argument("--date", required=True, help="a session present in the public database")
    ap.add_argument("--rounds", type=int, default=3, help="more than 3 hits the compute limit")
    ap.add_argument("--gap", type=float, default=15.0, help="seconds between rounds")
    ap.add_argument("--unit", help="systemd unit whose RSS to sample, e.g. undercurrent-api")
    ap.add_argument("--pid", type=int, action="append", help="process to sample instead")
    ap.add_argument("--collector-health", help="path of collector_health.json")
    ap.add_argument("--watch", type=float, default=90.0, help="collector baseline/after seconds")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")
    failures: list[str] = []

    def check(ok: bool, text: str) -> None:
        print(f"  {'ok  ' if ok else 'FAIL'} {text}")
        if not ok:
            failures.append(text)

    print("== guards")
    status, _, payload = call(base, "GET", "/v1/mode")
    public = status == 200 and json.loads(payload)["data"]["public_readonly"] is True
    check(public, f"GET /v1/mode -> {status}, public_readonly={public}")
    if not public:
        print("not in public mode: stopping before any write probe")
        return 1
    for method, path, want in (
        ("POST", "/v1/sim/orders", 403),
        ("POST", "/v1/sim/orders/1/cancel", 403),
        ("DELETE", "/v1/portfolio/sim_default", 403),
        ("GET", "/v1/pipeline", 404),
        ("GET", "/v1/dq/trend", 404),
        ("GET", "/docs", 404),
        ("GET", "/openapi.json", 404),
    ):
        status = call(base, method, path, {} if method == "POST" else None)[0]
        check(status == want, f"{method} {path} -> {status} (want {want})")

    pids = args.pid or (unit_pids(args.unit) if args.unit else [])
    before = during = after = []
    if args.collector_health:
        print(f"== collector baseline ({args.watch:.0f} s)")
        before = sample_for(args.collector_health, args.watch)
    idle_rss = rss_mb(pids) if pids else None
    memory = Sampler(lambda: rss_mb(pids) if pids else None, 0.2)
    rate = Sampler(
        lambda: msg_per_min(args.collector_health) if args.collector_health else None, 5.0
    )
    memory.start()
    rate.start()

    pretrade = {
        "symbol": "VIC",
        "side": "BUY",
        "as_of": f"{args.date}T10:30:00+07:00",
        "notional": "10000000000",
    }
    reads: list[tuple[int, float]] = []
    computes: list[tuple[int, float]] = []
    print(f"== load: {args.rounds} x ({READS} parallel reads + {COMPUTES} pre-trade)")
    for i in range(args.rounds):
        if i:
            time.sleep(args.gap)
        with ThreadPoolExecutor(max_workers=READS + COMPUTES) as pool:
            r = [pool.submit(call, base, "GET", p) for p in read_paths(args.date)]
            c = [
                pool.submit(call, base, "POST", "/v1/pretrade", pretrade)
                for _ in range(COMPUTES)
            ]
        reads += [f.result()[:2] for f in r]
        computes += [f.result()[:2] for f in c]
    during = rate.stop()
    rss = memory.stop()

    for name, results in (("reads", reads), ("pre-trade", computes)):
        codes: dict[int, int] = {}
        for status, _ in results:
            codes[status] = codes.get(status, 0) + 1
        ms = sorted(t for _, t in results)
        check(
            set(codes) == {200},
            f"{name}: status counts {codes}; median {statistics.median(ms):.0f} ms, "
            f"max {ms[-1]:.0f} ms",
        )
    if pids:
        peak = max(rss, default=0.0)
        check(0 < peak < 700, f"API RSS: idle {idle_rss:.0f} MB, peak {peak:.0f} MB (cap 700 MB)")
    else:
        print("  skip API RSS (no --unit or --pid)")
    if args.collector_health:
        print(f"== collector after ({args.watch:.0f} s)")
        after = sample_for(args.collector_health, args.watch)
        if not before or statistics.median(before) <= 0:
            check(False, "collector rate not measurable: run during a trading session")
        else:
            base_rate = statistics.median(before)
            for label, values in (("during", during), ("after", after)):
                low = statistics.median(values) if values else 0.0
                check(
                    low >= MIN_RATE_SHARE * base_rate,
                    f"collector msg_per_min {label}: median {low:.0f} vs baseline "
                    f"{base_rate:.0f}",
                )
    else:
        print("  skip collector rate (no --collector-health)")

    print("PASS" if not failures else f"FAILED ({len(failures)})")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
