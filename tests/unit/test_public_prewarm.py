"""infra/db/prewarm: every public GET for every locked day, with an honest report."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from undercurrent.api.public_mode import COMPUTE_ROUTES, LOCKED_DAY_ROUTES, READ_ROUTES

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "infra" / "db"
DAYS = ["2026-11-16", "2026-11-17"]


def _module() -> Any:
    spec = importlib.util.spec_from_file_location("uc_prewarm", DB / "prewarm.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _body(path: str, query: dict[str, list[str]]) -> dict[str, Any]:
    data: Any = {}
    day_page = re.fullmatch(r"/v1/(book|foreign)/[0-9-]+", path)
    if day_page and "kinds" in query:
        # The book screen's own request: its first ranked symbol and first PULL are shown.
        return {
            "quality": "OK",
            "data": {
                "ranking": [{"symbol": "TCX"}, {"symbol": "FPT"}],
                "events": [
                    {"event_id": 500, "kind": "REPRICE", "symbol": "FPT"},
                    {"event_id": 600, "kind": "PULL", "symbol": "FPT"},
                ],
            },
        }
    if day_page and day_page[1] == "foreign":
        symbols = ["BID", "SSI"] if path.endswith("16") else ["MSN", "VIC"]
        return {"quality": "OK", "data": {"ranking": [{"symbol": s} for s in symbols]}}
    if path == "/v1/method/examples":
        data = {"foreign_accum": {"symbol": "HPG", "session_date": "2026-11-17"}}
    elif path == "/v1/mode":
        data = {"public_readonly": True}
    elif path == "/v1/sim/orders":
        data = [
            {"order_id": 47, "status": "CANCELLED"},
            {"order_id": 41, "status": "FILLED"},
            {"order_id": 43, "status": "FILLED"},
            {"order_id": 45, "status": "PARTIAL"},
            {"order_id": 42, "status": "FILLED"},
        ]
    elif path == "/v1/sim/orders/43/fills" and "cursor" not in query:
        return {"quality": "OK", "data": {"items": []}, "next_cursor": "a+b="}
    elif path == "/v1/batch-eval":
        data = {"runs": [{"run_id": "run-1"}]}
    elif re.fullmatch(r"/v1/book/[0-9-]+", path):
        data = {"events": [{"event_id": int(path[-2:])}]}
    return {"quality": "OK", "data": data}


class _Site(ThreadingHTTPServer):
    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.seen: list[tuple[str, str | None]] = []
        self.status_for: dict[str, list[int]] = {}
        self.public = True


class _Handler(BaseHTTPRequestHandler):
    server: _Site

    def do_GET(self) -> None:  # noqa: N802
        parts = urlsplit(self.path)
        self.server.seen.append((self.path, self.headers.get("Origin")))
        queued = self.server.status_for.get(parts.path)
        status = queued.pop(0) if queued else 200
        body = _body(parts.path, parse_qs(parts.query))
        if parts.path == "/v1/mode" and not self.server.public:
            body["data"]["public_readonly"] = False
        self.send_response(status)
        cacheable = re.search(r"2026-11-1[67]", self.path) and status == 200
        self.send_header(
            "Cache-Control", "public, max-age=86400" if cacheable else "no-store"
        )
        self.send_header("CF-Cache-Status", "MISS")
        if status == 429:
            self.send_header("Retry-After", "2")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def site() -> Iterator[_Site]:
    server = _Site()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def _run(site: _Site, **kwargs: Any) -> tuple[int, str, list[float]]:
    lines: list[str] = []
    slept: list[float] = []
    code = _module().prewarm(
        f"http://127.0.0.1:{site.server_address[1]}",
        DAYS,
        symbols=["VIC"],
        slots=["10:30"],
        origin=kwargs.pop("origin", None),
        out=lines.append,
        sleep=slept.append,
        **kwargs,
    )
    return code, "\n".join(lines), slept


def _template_regex(template: str) -> str:
    return "^" + re.sub(r"\\\{[^}]+\\\}", "[^/]+", re.escape(template)) + "$"


def test_every_public_get_route_is_requested_and_day_routes_for_every_day(
    site: _Site,
) -> None:
    code, report, _ = _run(site)
    assert code == 0, report
    paths = [p for p, _ in site.seen]
    gets = {p for m, p in READ_ROUTES | COMPUTE_ROUTES if m == "GET"}
    for template in sorted(gets):
        pattern = _template_regex(template)
        hits = [p for p in paths if re.match(pattern, urlsplit(p).path)]
        assert hits, f"never requested: {template}"
        if template in LOCKED_DAY_ROUTES:
            for day in DAYS:
                assert any(day in p for p in hits), (template, day)
    # One book event per day, taken from that day's own book response.
    assert {"/v1/book/events/16", "/v1/book/events/17"} <= set(paths)
    assert len(paths) == len(set(paths)), "a URL was requested twice"


def test_urls_are_written_the_way_the_web_app_writes_them(site: _Site) -> None:
    """A cache keys on the exact URL, so encoding and parameter order must match."""
    _run(site)
    paths = {p for p, _ in site.seen}
    as_of = "2026-11-16T10%3A30%3A00%2B07%3A00"
    assert {
        "/v1/market/2026-11-16?at=10%3A30",
        "/v1/foreign/2026-11-16?at=10%3A30",
        "/v1/foreign/2026-11-16/VIC?limit=500",
        "/v1/book/2026-11-16/timeline?symbol=VIC",
        "/v1/risk/overview?date=2026-11-16&at=10%3A30",
        f"/v1/pretrade/context?symbol=VIC&as_of={as_of}&portfolio=sim_default",
        f"/v1/pretrade/cost-curve?symbol=VIC&side=BUY&as_of={as_of}&rho=0.10",
        f"/v1/pretrade/cost-surface?symbol=VIC&side=BUY&as_of={as_of}",
        "/v1/sim/orders/47/fills?limit=500",
    } <= paths


def test_each_screens_default_view_is_requested_for_every_day(site: _Site) -> None:
    code, report, _ = _run(site)
    assert code == 0, report
    paths = {p for p, _ in site.seen}
    for day in DAYS:
        assert {
            # Sidebar badges: the slot is fixed and the colon is not encoded.
            f"/v1/foreign/{day}?at=10:30",
            f"/v1/book/{day}?at=10:30",
            # Book screen, then the symbol and the event it selects.
            f"/v1/book/{day}?at=10%3A30&kinds=PULL%2CREPRICE&whole_day=true",
            f"/v1/book/{day}/timeline?symbol=TCX",
            f"/v1/book/{day}/terrain?symbol=TCX",
        } <= paths, day
    assert "/v1/book/events/600" in paths  # the first PULL, not the first event
    # Foreign screen: SSI where it is ranked, else the first ranked symbol.
    assert "/v1/foreign/2026-11-16/SSI?limit=500" in paths
    assert "/v1/foreign/2026-11-17/MSN?limit=500" in paths
    # Landing page: the worked example's series and the showcase order.
    assert {"/v1/foreign/2026-11-17/HPG", "/v1/orders/42/lifecycle"} <= paths
    # Blotter: the newest FILLED order, all pages of its fills.
    assert {
        "/v1/sim/orders/43",
        "/v1/sim/orders/43/fills?limit=500",
        "/v1/sim/orders/43/fills?limit=500&cursor=a%2Bb%3D",
    } <= paths


def test_report_gives_count_times_and_cache_headers(site: _Site) -> None:
    code, report, _ = _run(site)
    assert code == 0
    assert re.search(rf"requests: {len(site.seen)}\b", report)
    assert re.search(r"time ms: p50 \d+  p95 \d+  max \d+", report)
    assert "non-200: 0" in report
    assert re.search(r"cacheable: \d+  no-store: \d+", report)
    assert "cf-cache-status: MISS" in report
    assert "127.0.0.1" not in report  # the hostname stays out of pasted reports


def test_any_non_200_is_listed_and_fails_the_run(site: _Site) -> None:
    site.status_for["/v1/dq/2026-11-17"] = [500]
    code, report, _ = _run(site)
    assert code == 1
    assert "non-200: 1" in report
    assert "500 /v1/dq/2026-11-17" in report


def test_a_rate_limit_is_waited_out_and_reported(site: _Site) -> None:
    site.status_for["/v1/pretrade/cost-curve"] = [429]
    code, report, slept = _run(site)
    assert code == 0, report
    assert slept == [2.0]
    assert "rate-limit waits: 1" in report


def test_a_rate_limit_that_never_ends_is_a_non_200(site: _Site) -> None:
    site.status_for["/v1/health"] = [429] * 50
    code, report, slept = _run(site)
    assert code == 1
    assert "429 /v1/health" in report
    assert len(slept) <= 5


def test_the_web_origin_is_sent_so_browsers_share_the_cache_entry(site: _Site) -> None:
    _run(site, origin="https://web.example.com")
    assert {origin for _, origin in site.seen} == {"https://web.example.com"}


def test_it_stops_when_the_target_is_not_the_public_api(site: _Site) -> None:
    site.public = False
    code, report, _ = _run(site)
    assert code == 1
    assert [p for p, _ in site.seen] == ["/v1/mode"]


def test_the_script_needs_a_hostname_from_the_environment() -> None:
    r = subprocess.run(
        ["bash", str(DB / "prewarm.sh")],
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode != 0
    assert "UC_PUBLIC_HOST" in r.stderr
