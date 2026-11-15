"""Tolerant SSI wire envelopes — no mapper / no ref.daily_bar (F013)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SsiEnvelope(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str | int | None = None
    message: str | None = None
    data: Any = None


class DailyBarRow(BaseModel):
    """Loose row shape for quality checks; fields may be string or number."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    symbol: str | None = Field(default=None, alias="Symbol")
    trading_date: str | None = Field(default=None, alias="TradingDate")
    open_price: float | str | None = Field(default=None, alias="OpenPrice")
    high_price: float | str | None = Field(default=None, alias="HighestPrice")
    low_price: float | str | None = Field(default=None, alias="LowestPrice")
    close_price: float | str | None = Field(default=None, alias="ClosePrice")
    close_adj: float | str | None = Field(default=None, alias="ClosePriceAdjusted")
    volume: float | str | None = Field(default=None, alias="TotalMatchVol")
    value: float | str | None = Field(default=None, alias="TotalMatchVal")
