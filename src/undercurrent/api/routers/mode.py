"""GET /v1/mode — what the console may offer. No database access."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from undercurrent.api.envelope import wrap

router = APIRouter(tags=["mode"])


@router.get("/mode")
def get_mode(request: Request) -> dict[str, Any]:
    return wrap(
        {"public_readonly": request.app.state.public is not None},
        data_as_of=None,
        mode="REPLAY",
        source="NEO",
        quality="OK",
    )
