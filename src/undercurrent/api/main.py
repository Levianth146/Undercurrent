"""FastAPI app factory for Undercurrent Read API (F008)."""

from __future__ import annotations

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from undercurrent.api.security import assert_bind_allowed, require_api_key
from undercurrent.common.settings import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    assert_bind_allowed(settings)

    app = FastAPI(
        title="Undercurrent Read API",
        version="1.0.0",
        description="Academic analysis tool — not investment advice.",
    )
    if settings.uc_cors_origin:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[settings.uc_cors_origin],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    deps = [Depends(require_api_key)]

    from undercurrent.api.routers import (
        bars,
        batch_eval,
        book,
        dq,
        foreign,
        health,
        portfolio,
        pretrade,
        sessions,
        sim_orders,
    )

    for mod in (
        health,
        sessions,
        dq,
        foreign,
        book,
        bars,
        pretrade,
        sim_orders,
        portfolio,
        batch_eval,
    ):
        app.include_router(mod.router, prefix="/v1", dependencies=deps)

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
