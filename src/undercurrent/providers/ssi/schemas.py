"""Tolerant SSI wire envelopes — ssi-sdk 3 snake_case; no mapper (F013)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class SsiEnvelope(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str | int | None = None
    message: str | None = None
    data: Any = None


class DailyBarRow(BaseModel):
    """ssi-sdk 3 daily securities summary row (snake_case)."""

    model_config = ConfigDict(extra="allow")

    symbol: str | None = None
    trading_date: str | None = None
    open_price: float | str | None = None
    high_price: float | str | None = None
    low_price: float | str | None = None
    close_price: float | str | None = None
    average_price: float | str | None = None
    total_match: float | str | None = None
    total_match_value: float | str | None = None
    total_deal: float | str | None = None
    total_deal_value: float | str | None = None
    total_foreign_buy: float | str | None = None
    total_foreign_buy_value: float | str | None = None
    total_foreign_sell: float | str | None = None
    total_foreign_sell_value: float | str | None = None
    remain_foreign_room: float | str | None = None
    total_foreign_room: float | str | None = None
    ceiling: float | str | None = None
    floor: float | str | None = None
    ref_price: float | str | None = None
