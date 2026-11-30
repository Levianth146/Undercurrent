"""PUBLIC_READONLY: what an anonymous visitor may call, and how often.

Two layers, both active only when ``PUBLIC_READONLY`` is set:

1. ``ReadOnlyMethodGate`` (ASGI) answers 403 to every unsafe method on every path,
   before routing. The single exception is ``POST /v1/pretrade``, which only computes.
2. ``enforce_public_policy`` (route dependency) classifies the matched route. A route
   that is in none of the sets below is hidden (404), so a new route is closed until
   someone lists it. The same dependency applies the per-IP limits, lets one
   compute request run at a time, and keeps reads within the database connection pool.

State is in process memory: the public deployment runs exactly one uvicorn worker.
The client IP is ``request.client.host``; behind a local reverse proxy uvicorn takes it
from ``X-Forwarded-For`` (``--proxy-headers --forwarded-allow-ips=127.0.0.1``).
"""

from __future__ import annotations

import asyncio
import math
import time
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.routing import APIRoute
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from undercurrent.common.settings import Settings

Route = tuple[str, str]  # (method, route template)

COMPUTE_ROUTES: frozenset[Route] = frozenset(
    {
        ("POST", "/v1/pretrade"),
        ("GET", "/v1/pretrade/cost-curve"),
        ("GET", "/v1/pretrade/cost-surface"),
    }
)
WRITE_ROUTES: frozenset[Route] = frozenset(
    {
        ("POST", "/v1/sim/orders"),
        ("POST", "/v1/sim/orders/{order_id}/cancel"),
    }
)
# Used only by the Ops workspace.
HIDDEN_ROUTES: frozenset[Route] = frozenset(
    {
        ("GET", "/v1/pipeline"),
        ("GET", "/v1/dq/trend"),
    }
)
READ_ROUTES: frozenset[Route] = frozenset(
    {
        ("GET", "/v1/bars/{session_date}/{symbol}"),
        ("GET", "/v1/batch-eval"),
        ("GET", "/v1/batch-eval/{run_id}"),
        ("GET", "/v1/book/events/{event_id}"),
        ("GET", "/v1/book/{session_date}"),
        ("GET", "/v1/book/{session_date}/terrain"),
        ("GET", "/v1/book/{session_date}/timeline"),
        ("GET", "/v1/calendar"),
        ("GET", "/v1/context"),
        # Overview and status bar read the selected day's quality.
        ("GET", "/v1/dq/{session_date}"),
        ("GET", "/v1/foreign/{session_date}"),
        ("GET", "/v1/foreign/{session_date}/{symbol}"),
        ("GET", "/v1/health"),
        ("GET", "/v1/landing"),
        ("GET", "/v1/market/{session_date}"),
        ("GET", "/v1/market/{session_date}/intraday"),
        # The landing page shows these worked examples.
        ("GET", "/v1/method/examples"),
        ("GET", "/v1/mode"),
        ("GET", "/v1/orders/{order_id}/lifecycle"),
        ("GET", "/v1/portfolio/{code}"),
        ("GET", "/v1/portfolio/{code}/analysis"),
        ("GET", "/v1/portfolios"),
        ("GET", "/v1/pretrade/context"),
        ("GET", "/v1/risk/overview"),
        ("GET", "/v1/sessions"),
        ("GET", "/v1/sim/orders"),
        ("GET", "/v1/sim/orders/{order_id}"),
        ("GET", "/v1/sim/orders/{order_id}/fills"),
        ("GET", "/v1/symbols"),
    }
)

# Database connections of the public API. Its role allows 16 and the server 20
# (infra/ec2/docker-compose.public.yml), which also leaves room for the owner's psql.
PUBLIC_DB_POOL = 8
# One connection is left for the single running computation.
READ_CONCURRENCY = PUBLIC_DB_POOL - 1
READ_WAIT_SEC = 30.0

# Per IP. A console page load is about 25 reads. Opening the pre-trade screen, or changing
# its date or slot, is 3 computes (ticket, cost curve, cost surface).
READ_BURST = 200
COMPUTE_BURST = 18
# Computes waiting behind the running one, and how long each may wait.
COMPUTE_QUEUE_MAX = 4
COMPUTE_WAIT_SEC = 15.0

# The only accepted body is the pre-trade request, a few hundred bytes. The tunnel in
# front has no limit of this size.
MAX_BODY_BYTES = 16 * 1024

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_PROVIDER_CREDENTIALS = (
    "neo_username",
    "neo_password",
    "ssi_client_id",
    "ssi_api_key",
    "ssi_api_secret",
    "ssi_private_key",
)
_MESSAGES = {
    "PUBLIC_READONLY": (
        "Bản công khai chỉ đọc: thao tác này bị tắt.",
        "This public site is read-only: this action is disabled.",
    ),
    "RATE_LIMITED": (
        "Bạn gửi quá nhiều yêu cầu. Hãy thử lại sau ít giây.",
        "Too many requests. Please try again in a few seconds.",
    ),
    "BODY_TOO_LARGE": (
        "Yêu cầu quá lớn.",
        "The request is too large.",
    ),
    "COMPUTE_BUSY": (
        "Máy chủ đang bận. Hãy thử lại sau ít giây.",
        "The server is busy. Please try again in a few seconds.",
    ),
}


def _detail(code: str) -> dict[str, str]:
    vi, en = _MESSAGES[code]
    return {"error": code, "message_vi": vi, "message_en": en}


def assert_public_safe(settings: Settings) -> None:
    """Refuse to start a public API whose environment could leak or open something.

    Names the offending variables; never their values.
    """
    if not settings.public_readonly:
        return
    present = [n.upper() for n in _PROVIDER_CREDENTIALS if getattr(settings, n)]
    if present:
        raise RuntimeError(
            "PUBLIC_READONLY: the public API must not hold provider credentials; "
            f"remove from its environment: {', '.join(present)}"
        )
    if "*" in cors_origins(settings):
        raise RuntimeError("PUBLIC_READONLY: UC_CORS_ORIGIN must list exact origins, not '*'")


def cors_origins(settings: Settings) -> list[str]:
    """``UC_CORS_ORIGIN`` is a comma-separated allowlist of exact origins."""
    parts = (p.strip().rstrip("/") for p in settings.uc_cors_origin.split(","))
    return [p for p in parts if p]


def route_table(app: FastAPI) -> set[Route]:
    """Every (method, template) the app serves under /v1."""
    paths = {p for p in _openapi_paths(app) if p.startswith("/v1/")}
    return {(method.upper(), p) for p in paths for method in _openapi_paths(app)[p]}


def _openapi_paths(app: FastAPI) -> dict[str, dict[str, object]]:
    paths: dict[str, dict[str, object]] = app.openapi().get("paths") or {}
    return paths


async def _bounded_body(receive: Receive) -> Receive | None:
    """Read the whole body up to the cap and replay it; None when it is larger."""
    body = bytearray()
    more = True
    while more:
        message = await receive()
        if message["type"] != "http.request":
            break
        body += message.get("body", b"")
        if len(body) > MAX_BODY_BYTES:
            return None
        more = message.get("more_body", False)
    pending: list[Message] = [{"type": "http.request", "body": bytes(body), "more_body": False}]

    async def replay() -> Message:
        return pending.pop() if pending else await receive()

    return replay


class ReadOnlyMethodGate:
    """403 for every unsafe method except the pure pre-trade computation.

    That one request has its body capped at ``MAX_BODY_BYTES`` (413).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            method, path = scope["method"], scope["path"]
            if method not in _SAFE_METHODS:
                if (method, path) not in COMPUTE_ROUTES:
                    response = JSONResponse(
                        {"detail": _detail("PUBLIC_READONLY")}, status_code=403
                    )
                    await response(scope, receive, send)
                    return
                bounded = await _bounded_body(receive)
                if bounded is None:
                    response = JSONResponse(
                        {"detail": _detail("BODY_TOO_LARGE")}, status_code=413
                    )
                    await response(scope, receive, send)
                    return
                receive = bounded
        elif scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        await self.app(scope, receive, send)


class TokenBuckets:
    """One token bucket per key; the least recently seen keys are dropped."""

    def __init__(
        self,
        *,
        per_min: float,
        burst: int,
        max_keys: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._rate = per_min / 60.0
        self._burst = float(burst)
        self._max_keys = max_keys
        self._clock = clock
        self._state: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def __len__(self) -> int:
        return len(self._state)

    def take(self, key: str) -> float:
        """Take one token. Returns 0 on success, else seconds until one is available."""
        now = self._clock()
        tokens, seen = self._state.pop(key, (self._burst, now))
        tokens = min(self._burst, tokens + (now - seen) * self._rate)
        wait = 0.0
        if tokens >= 1.0:
            tokens -= 1.0
        else:
            wait = (1.0 - tokens) / self._rate if self._rate > 0 else 60.0
        self._state[key] = (tokens, now)
        if len(self._state) > self._max_keys:
            self._state.popitem(last=False)
        return wait


class ComputeBusy(Exception):
    """The running computation plus the queue are full, or the wait ran out."""


class ComputeGate:
    """One computation at a time, with a short bounded queue."""

    def __init__(
        self, *, queue_max: int = COMPUTE_QUEUE_MAX, wait_sec: float = COMPUTE_WAIT_SEC
    ) -> None:
        self._slot = asyncio.Semaphore(1)
        self._queue_max = queue_max
        self._wait_sec = wait_sec
        self._waiting = 0

    async def acquire(self) -> None:
        if self._slot.locked() and self._waiting >= self._queue_max:
            raise ComputeBusy
        self._waiting += 1
        try:
            await asyncio.wait_for(self._slot.acquire(), self._wait_sec)
        except TimeoutError as exc:
            raise ComputeBusy from exc
        finally:
            self._waiting -= 1

    def release(self) -> None:
        self._slot.release()


class PublicState:
    """Limiters for one app instance."""

    def __init__(self, settings: Settings) -> None:
        self.reads = TokenBuckets(per_min=settings.uc_rate_read_per_min, burst=READ_BURST)
        self.computes = TokenBuckets(
            per_min=settings.uc_rate_compute_per_min, burst=COMPUTE_BURST
        )
        self.gate = ComputeGate()
        self.read_slots = asyncio.Semaphore(READ_CONCURRENCY)


def _busy() -> HTTPException:
    return HTTPException(
        status_code=503, detail=_detail("COMPUTE_BUSY"), headers={"Retry-After": "5"}
    )


async def enforce_public_policy(request: Request) -> AsyncIterator[None]:
    """Route classification, per-IP limits and the compute gate. No-op when not public."""
    state: PublicState | None = request.app.state.public
    if state is None:
        yield
        return
    matched = request.scope.get("route")
    template = matched.path if isinstance(matched, APIRoute) else request.url.path
    if not template.startswith("/v1/"):
        template = f"/v1{template}"
    method = "GET" if request.method == "HEAD" else request.method
    route = (method, template)
    if route in WRITE_ROUTES:
        raise HTTPException(status_code=403, detail=_detail("PUBLIC_READONLY"))
    is_compute = route in COMPUTE_ROUTES
    if not is_compute and route not in READ_ROUTES:
        raise HTTPException(status_code=404, detail="Not Found")

    ip = request.client.host if request.client else "unknown"
    wait = (state.computes if is_compute else state.reads).take(ip)
    if wait > 0:
        raise HTTPException(
            status_code=429,
            detail=_detail("RATE_LIMITED"),
            headers={"Retry-After": str(math.ceil(wait))},
        )
    if not is_compute:
        try:
            await asyncio.wait_for(state.read_slots.acquire(), READ_WAIT_SEC)
        except TimeoutError as exc:
            raise _busy() from exc
        try:
            yield
        finally:
            state.read_slots.release()
        return
    gate = state.gate
    try:
        await gate.acquire()
    except ComputeBusy as exc:
        raise _busy() from exc
    try:
        yield
    finally:
        gate.release()
