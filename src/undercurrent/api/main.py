"""FastAPI app factory for Undercurrent Read API (F008)."""

from __future__ import annotations

from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from undercurrent.api.params import refuse_bad_request, reject_nul
from undercurrent.api.public_mode import (
    CacheHeaders,
    PublicState,
    ReadOnlyMethodGate,
    assert_public_safe,
    cors_origins,
    enforce_public_policy,
)
from undercurrent.api.security import assert_bind_allowed, require_api_key
from undercurrent.common.sentry_setup import init_api_sentry
from undercurrent.common.settings import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    assert_bind_allowed(settings)
    assert_public_safe(settings)
    init_api_sentry(
        settings.sentry_dsn_api,
        environment=settings.sentry_environment,
        settings=settings,
    )

    public = settings.public_readonly
    app = FastAPI(
        title="Undercurrent Read API",
        version="1.0.0",
        description="Academic analysis tool — not investment advice.",
        docs_url=None if public else "/docs",
        redoc_url=None if public else "/redoc",
        openapi_url=None if public else "/openapi.json",
    )
    app.state.public = PublicState(settings) if public else None
    app.add_exception_handler(RequestValidationError, refuse_bad_request)
    # Middleware added later wraps earlier ones: CORS stays outermost so that
    # browsers can read refusals.
    if public:
        app.add_middleware(ReadOnlyMethodGate)
        app.add_middleware(CacheHeaders)
    origins = cors_origins(settings)
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=not public,
            allow_methods=["GET", "POST", "OPTIONS"] if public else ["*"],
            allow_headers=["Accept", "Content-Type"] if public else ["*"],
            expose_headers=["Retry-After"],
        )

    deps = [Depends(require_api_key), Depends(enforce_public_policy), Depends(reject_nul)]

    from undercurrent.api.routers import (
        bars,
        batch_eval,
        book,
        context_bar,
        dq,
        foreign,
        health,
        landing,
        market,
        method_examples,
        mode,
        orders_lifecycle,
        pipeline,
        portfolio,
        pretrade,
        reference,
        risk_overview,
        sessions,
        sim_orders,
    )

    for mod in (
        health,
        sessions,
        context_bar,
        dq,
        foreign,
        book,
        bars,
        market,
        pretrade,
        sim_orders,
        orders_lifecycle,
        portfolio,
        risk_overview,
        batch_eval,
        method_examples,
        pipeline,
        reference,
        landing,
        mode,
    ):
        app.include_router(mod.router, prefix="/v1", dependencies=deps)

    dist = Path(settings.uc_web_dist).expanduser()
    if not dist.is_absolute():
        dist = Path.cwd() / dist
    if dist.is_dir() and (dist / "index.html").is_file():
        from fastapi.responses import FileResponse

        index_html = dist / "index.html"

        # SPA deep links (B1): / and /app/* serve index.html; assets still via StaticFiles.
        # include_in_schema=False — FileResponse must not enter OpenAPI (Pydantic rebuild).
        @app.get("/", include_in_schema=False)
        def spa_landing() -> FileResponse:
            return FileResponse(index_html)

        @app.get("/app", include_in_schema=False)
        @app.get("/app/{full_path:path}", include_in_schema=False)
        def spa_app(full_path: str = "") -> FileResponse:
            del full_path
            return FileResponse(index_html)

        # Registered after /v1 routers so API paths keep precedence.
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="web")

    return app


app = create_app()


def main() -> None:
    import uvicorn

    s = get_settings()
    assert_bind_allowed(s)
    uvicorn.run(
        "undercurrent.api.main:app",
        host=s.uc_api_host,
        port=s.uc_api_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
