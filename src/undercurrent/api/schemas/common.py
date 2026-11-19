"""Shared pagination and envelope-adjacent models."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class PaginationParams(BaseModel):
    limit: int = Field(default=100, ge=1, le=500)
    cursor: str | None = None

    @field_validator("limit")
    @classmethod
    def _cap(cls, v: int) -> int:
        if v > 500:
            raise ValueError("limit must be <= 500")
        return v
