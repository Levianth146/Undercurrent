"""PUBLIC_READONLY: writes 403, Ops/docs hidden, per-IP limits, one compute at a time.

No database: every case is decided before a route handler runs (``db_conn`` is stubbed).
"""

from __future__ import annotations

import ast
import asyncio
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from undercurrent.api.deps import db_conn
from undercurrent.api.main import create_app
from undercurrent.api.public_mode import (
    COMPUTE_ROUTES,
    HIDDEN_ROUTES,
    READ_ROUTES,
    WRITE_ROUTES,
    ComputeBusy,
    ComputeGate,
    TokenBuckets,
    route_table,
)

ROOT = Path(__file__).resolve().parents[3]
_CREDENTIALS = (
    "NEO_USERNAME",
    "NEO_PASSWORD",
    "SSI_CLIENT_ID",
    "SSI_API_KEY",
    "SSI_API_SECRET",
    "SSI_PRIVATE_KEY",
)


def _env(monkeypatch: pytest.MonkeyPatch, *, public: bool, **extra: str) -> None:
    for name in (*_CREDENTIALS, "UC_API_KEY", "UC_CORS_ORIGIN", "SENTRY_DSN_API"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("PUBLIC_READONLY", "true" if public else "false")
    for name, value in extra.items():
        monkeypatch.setenv(name, value)


def _client(monkeypatch: pytest.MonkeyPatch, *, public: bool = True, **extra: str) -> TestClient:
    _env(monkeypatch, public=public, **extra)
    app = create_app()

    def _no_db() -> Iterator[None]:
        yield None

    app.dependency_overrides[db_conn] = _no_db
    return TestClient(app, raise_server_exceptions=False)


def _concrete(path: str) -> str:
    """Fill route templates with harmless values."""
    return re.sub(r"\{[^}]+\}", "1", path)


@pytest.mark.parametrize(("method", "path"), sorted(WRITE_ROUTES))
def test_every_write_endpoint_is_403(
    monkeypatch: pytest.MonkeyPatch, method: str, path: str
) -> None:
    r = _client(monkeypatch).request(method, _concrete(path), json={})
    assert r.status_code == 403
    detail = r.json()["detail"]
    assert detail["error"] == "PUBLIC_READONLY"
    assert detail["message_vi"] and detail["message_en"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/v1/portfolio/sim_default"),
        ("PUT", "/v1/portfolio/sim_default"),
        ("DELETE", "/v1/sim/orders/1"),
        ("PATCH", "/v1/sim/orders/1"),
        ("POST", "/v1/portfolio/reset"),
        ("POST", "/v1/cycle"),
        ("POST", "/v1/locks"),
        ("DELETE", "/v1/pretrade"),
        ("POST", "/v1/pretrade/cost-curve"),
        ("POST", "/anything"),
    ],
)
def test_unsafe_methods_are_403_even_without_a_route(
    monkeypatch: pytest.MonkeyPatch, method: str, path: str
) -> None:
    assert _client(monkeypatch).request(method, path).status_code == 403


def test_owner_key_does_not_reopen_cancel(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(monkeypatch, UC_API_KEY="k")
    r = client.post("/v1/sim/orders/1/cancel", headers={"X-API-Key": "k"})
    assert r.status_code == 403


@pytest.mark.parametrize(("method", "path"), sorted(HIDDEN_ROUTES))
def test_ops_routes_are_404(monkeypatch: pytest.MonkeyPatch, method: str, path: str) -> None:
    r = _client(monkeypatch).request(method, _concrete(path))
    assert r.status_code == 404
    assert r.json() == {"detail": "Not Found"}


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_404(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    r = _client(monkeypatch, UC_WEB_DIST="/nonexistent").get(path)
    assert r.status_code == 404


def test_every_route_is_classified(monkeypatch: pytest.MonkeyPatch) -> None:
    """A new route must be added to exactly one public-mode set before it ships."""
    _env(monkeypatch, public=False)
    actual = route_table(create_app())
    sets = (READ_ROUTES, COMPUTE_ROUTES, WRITE_ROUTES, HIDDEN_ROUTES)
    classified = set().union(*sets)
    assert actual - classified == set(), "unclassified routes"
    assert classified - actual == set(), "classified routes that no longer exist"
    assert sum(len(s) for s in sets) == len(classified), "a route is in two sets"


def test_unclassified_route_is_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import public_mode

    monkeypatch.setattr(public_mode, "READ_ROUTES", READ_ROUTES - {("GET", "/v1/mode")})
    assert _client(monkeypatch).get("/v1/mode").status_code == 404


@pytest.mark.parametrize("public", [True, False])
def test_mode_endpoint_reports_flag(monkeypatch: pytest.MonkeyPatch, public: bool) -> None:
    body = _client(monkeypatch, public=public).get("/v1/mode").json()
    assert body["data"] == {"public_readonly": public}


def test_local_mode_keeps_writes_docs_and_no_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(monkeypatch, public=False, UC_RATE_READ_PER_MIN="1")
    assert client.post("/v1/sim/orders", json={}).status_code == 422  # reached validation
    assert client.get("/openapi.json").status_code == 200
    assert {client.get("/v1/mode").status_code for _ in range(300)} == {200}


def test_public_mode_default_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.common.settings import Settings

    monkeypatch.delenv("PUBLIC_READONLY", raising=False)
    assert Settings(_env_file=None).public_readonly is False


@pytest.mark.parametrize("name", _CREDENTIALS)
def test_public_mode_refuses_to_start_with_provider_credentials(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    _env(monkeypatch, public=True, **{name: "x-secret-value"})
    with pytest.raises(RuntimeError, match=name) as err:
        create_app()
    assert "x-secret-value" not in str(err.value)


def test_public_mode_refuses_wildcard_cors(monkeypatch: pytest.MonkeyPatch) -> None:
    _env(monkeypatch, public=True, UC_CORS_ORIGIN="*")
    with pytest.raises(RuntimeError, match="UC_CORS_ORIGIN"):
        create_app()


def test_cors_allowlist_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(
        monkeypatch, UC_CORS_ORIGIN="https://a.example.app, https://b.example.app/"
    )
    for origin in ("https://a.example.app", "https://b.example.app"):
        r = client.get("/v1/mode", headers={"Origin": origin})
        assert r.headers["access-control-allow-origin"] == origin
        assert "access-control-allow-credentials" not in r.headers
    r = client.get("/v1/mode", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers
    # Browsers must be able to read refusals too.
    blocked = client.post(
        "/v1/sim/orders", json={}, headers={"Origin": "https://a.example.app"}
    )
    assert blocked.status_code == 403
    assert blocked.headers["access-control-allow-origin"] == "https://a.example.app"


def test_read_limit_is_per_ip_and_returns_429(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import public_mode

    monkeypatch.setattr(public_mode, "READ_BURST", 3)
    client = _client(monkeypatch, UC_RATE_READ_PER_MIN="1")
    assert [client.get("/v1/mode").status_code for _ in range(3)] == [200, 200, 200]
    r = client.get("/v1/mode", headers={"Origin": "https://a.example.app"})
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) >= 1
    detail = r.json()["detail"]
    assert detail["error"] == "RATE_LIMITED"
    assert detail["message_vi"] and detail["message_en"]
    other = TestClient(client.app, client=("203.0.113.9", 5000))
    assert other.get("/v1/mode").status_code == 200


def test_compute_limit_is_stricter_than_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import public_mode

    monkeypatch.setattr(public_mode, "COMPUTE_BURST", 2)
    client = _client(monkeypatch, UC_RATE_COMPUTE_PER_MIN="1")
    # Empty body fails validation after the limiter has counted the call.
    codes = [client.post("/v1/pretrade", json={}).status_code for _ in range(3)]
    assert codes == [422, 422, 429]
    assert client.get("/v1/mode").status_code == 200


def test_busy_compute_is_503_with_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(monkeypatch)

    class _AlwaysBusy(ComputeGate):
        async def acquire(self) -> None:
            raise ComputeBusy

    client.app.state.public.gate = _AlwaysBusy()
    r = client.post("/v1/pretrade", json={})
    assert r.status_code == 503
    assert int(r.headers["retry-after"]) >= 1
    detail = r.json()["detail"]
    assert detail["error"] == "COMPUTE_BUSY"
    assert detail["message_vi"] and detail["message_en"]


def test_gate_runs_one_at_a_time_queues_then_refuses() -> None:
    async def scenario() -> None:
        gate = ComputeGate(queue_max=1, wait_sec=5)
        await gate.acquire()
        queued = asyncio.create_task(gate.acquire())
        await asyncio.sleep(0)
        assert not queued.done()
        with pytest.raises(ComputeBusy):  # queue is full
            await gate.acquire()
        gate.release()
        await asyncio.wait_for(queued, 1)
        gate.release()

    asyncio.run(scenario())


def test_gate_wait_times_out_and_stays_usable() -> None:
    async def scenario() -> None:
        gate = ComputeGate(queue_max=2, wait_sec=0.01)
        await gate.acquire()
        with pytest.raises(ComputeBusy):
            await gate.acquire()
        gate.release()
        await gate.acquire()
        gate.release()

    asyncio.run(scenario())


def test_token_bucket_refills_with_time() -> None:
    now = [0.0]
    buckets = TokenBuckets(per_min=60, burst=2, clock=lambda: now[0])
    assert [buckets.take("a"), buckets.take("a")] == [0.0, 0.0]
    assert buckets.take("a") == pytest.approx(1.0)  # 1 token per second
    now[0] = 1.0
    assert buckets.take("a") == 0.0


def test_token_bucket_memory_is_bounded() -> None:
    buckets = TokenBuckets(per_min=60, burst=2, max_keys=100, clock=lambda: 0.0)
    for i in range(1000):
        buckets.take(f"ip-{i}")
    assert len(buckets) == 100


def test_public_pool_stays_far_below_the_database_role_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Parallel query workers count against the role's CONNECTION LIMIT, like clients."""
    from undercurrent.api import deps
    from undercurrent.api.public_mode import PUBLIC_DB_POOL

    _env(monkeypatch, public=True)
    deps.get_engine.cache_clear()
    pool = deps.get_engine().pool
    deps.get_engine.cache_clear()
    assert (pool.size(), pool._max_overflow) == (PUBLIC_DB_POOL, 0)
    role = (ROOT / "infra" / "db" / "readonly_role.sql").read_text()
    limit = int(re.search(r"CONNECTION LIMIT (\d+)", role)[1])  # type: ignore[index]
    assert PUBLIC_DB_POOL * 2 <= limit


def test_reads_never_outnumber_database_connections(monkeypatch: pytest.MonkeyPatch) -> None:
    """Extra reads wait in the event loop, not in a thread blocked on the pool."""
    import threading
    import time

    import httpx

    from undercurrent.api.public_mode import PUBLIC_DB_POOL

    client = _client(monkeypatch)
    lock = threading.Lock()
    running = [0, 0]  # now, peak

    def _slow_db() -> Iterator[None]:
        with lock:
            running[0] += 1
            running[1] = max(running)
        time.sleep(0.05)
        try:
            yield None
        finally:
            with lock:
                running[0] -= 1

    client.app.dependency_overrides[db_conn] = _slow_db

    async def burst() -> None:
        transport = httpx.ASGITransport(app=client.app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as http:
            await asyncio.gather(*(http.get("/v1/sim/orders") for _ in range(30)))

    asyncio.run(burst())
    assert 1 < running[1] <= PUBLIC_DB_POOL - 1


# ── No route reaches NEO/SSI credentials or real orders ─────────────────────

_SRC = ROOT / "src"
_FORBIDDEN_MODULES = (
    "undercurrent.providers.neo.auth",
    "undercurrent.providers.neo.rest",
    "undercurrent.providers.neo.stream",
    "undercurrent.providers.ssi",
    "undercurrent.collector",
    "undercurrent.cycle",
)
_CREDENTIAL_ATTR = re.compile(
    r"\b(neo_username|neo_password|ssi_client_id|ssi_api_key|ssi_api_secret|"
    r"ssi_private_key|ssi_token_cache)\b"
)
# Reads credentials only to redact them from error reports; the guard reads them to refuse.
_CREDENTIAL_READERS = {"undercurrent.common.sentry_setup", "undercurrent.api.public_mode"}
_NETWORK_LIBS = {"httpx", "requests", "aiohttp", "websockets", "websocket", "http", "socket"}


def _module_path(module: str) -> Path | None:
    p = _SRC.joinpath(*module.split("."))
    if p.with_suffix(".py").is_file():
        return p.with_suffix(".py")
    return p / "__init__.py" if (p / "__init__.py").is_file() else None


def _imports(tree: ast.Module) -> Iterator[str]:
    """All imports, including function-level ones, except inside CLI ``main()`` bodies."""
    stack: list[ast.AST] = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            continue
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module
            yield from (f"{node.module}.{a.name}" for a in node.names)
        stack.extend(ast.iter_child_nodes(node))


def _api_import_closure() -> dict[str, ast.Module]:
    api = _SRC / "undercurrent" / "api"
    todo = [
        "undercurrent.api." + ".".join(p.relative_to(api).with_suffix("").parts)
        for p in api.rglob("*.py")
    ]
    seen: dict[str, ast.Module] = {}
    external: set[str] = set()
    while todo:
        module = todo.pop().removesuffix(".__init__")
        path = _module_path(module)
        if module in seen or path is None:
            continue
        seen[module] = ast.parse(path.read_text(encoding="utf-8"))
        for name in _imports(seen[module]):
            if name.startswith("undercurrent"):
                parts = name.split(".")
                todo.extend(".".join(parts[:k]) for k in range(1, len(parts) + 1))
            else:
                external.add(name.split(".")[0])
    assert external & _NETWORK_LIBS == set(), "API code gained an outbound network client"
    return seen


def test_api_import_closure_has_no_provider_clients_or_credentials() -> None:
    closure = _api_import_closure()
    assert "undercurrent.execution.pretrade" in closure  # the walk really walked
    bad = sorted(
        m for m in closure if any(m == f or m.startswith(f + ".") for f in _FORBIDDEN_MODULES)
    )
    assert bad == []
    readers = {
        m
        for m in closure
        if _CREDENTIAL_ATTR.search(_module_path(m).read_text(encoding="utf-8"))  # type: ignore[union-attr]
    }
    assert readers - _CREDENTIAL_READERS - {"undercurrent.common.settings"} == set()


def test_api_never_calls_a_cli_main() -> None:
    """The closure skips ``main()`` bodies, so API code must not call one."""
    for path in (_SRC / "undercurrent" / "api").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module != "undercurrent.api.main":
                assert "main" not in {a.name for a in node.names}, path


def test_audit_doc_lists_every_route_with_the_right_verdict() -> None:
    doc = (ROOT / "docs" / "PUBLIC_API_AUDIT.md").read_text(encoding="utf-8")
    rows = {
        (m[1], m[2]): m[3]
        for m in re.finditer(r"^\| (GET|POST) \| `([^`]+)` \| (yes|no)\b", doc, re.M)
    }
    expected = {r: "yes" for r in READ_ROUTES | COMPUTE_ROUTES}
    expected |= {r: "no" for r in WRITE_ROUTES | HIDDEN_ROUTES}
    assert rows == expected
