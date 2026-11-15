"""Tolerant NEO REST envelopes (extra=allow)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class NeoEnvelope(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: int | None = None
    code: str | None = None
    message: str | None = None
    timestamp: str | None = None
    data: Any = None


class AuthData(BaseModel):
    model_config = ConfigDict(extra="allow")

    access_token: str
    token_type: str | None = None
    refresh_token: str | None = None
    expires_in: int = Field(default=10800)


class AuthEnvelope(NeoEnvelope):
    data: AuthData | None = None
