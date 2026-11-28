"""Canonical silver models (pydantic v2). Prices Decimal; volumes int."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TsSource = Literal["RECV", "EXCHANGE"]


class QuoteSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exchange_ts: datetime
    recv_ts: datetime
    symbol: str
    provider: str = "NEO"
    session_date: date
    phase: str
    ts_source: TsSource
    payload_hash: bytes
    bronze_ref: str | None = None
    last_px: Decimal | None = None
    last_vol: int | None = None
    cum_vol: int | None = None
    cum_val: Decimal | None = None
    pct_change: Decimal | None = None  # percentPriceChange, 2 dp (not persisted)
    open_px: Decimal | None = None
    high_px: Decimal | None = None
    low_px: Decimal | None = None
    ref_px: Decimal | None = None
    ceil_px: Decimal | None = None
    floor_px: Decimal | None = None
    bid_px_1: Decimal | None = None
    bid_qty_1: int | None = None
    bid_px_2: Decimal | None = None
    bid_qty_2: int | None = None
    bid_px_3: Decimal | None = None
    bid_qty_3: int | None = None
    ask_px_1: Decimal | None = None
    ask_qty_1: int | None = None
    ask_px_2: Decimal | None = None
    ask_qty_2: int | None = None
    ask_px_3: Decimal | None = None
    ask_qty_3: int | None = None
    quality_flags: list[str] = Field(default_factory=list)


class ForeignSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exchange_ts: datetime
    recv_ts: datetime
    symbol: str
    provider: str = "NEO"
    session_date: date
    ts_source: TsSource
    payload_hash: bytes
    bronze_ref: str | None = None
    cum_buy_vol: int | None = None
    cum_sell_vol: int | None = None
    cum_buy_val: Decimal | None = None
    cum_sell_val: Decimal | None = None
    room_remaining: int | None = None
    room_total: int | None = None
    quality_flags: list[str] = Field(default_factory=list)


class IndexSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exchange_ts: datetime
    recv_ts: datetime
    symbol: str
    provider: str = "NEO"
    session_date: date
    ts_source: TsSource
    payload_hash: bytes
    bronze_ref: str | None = None
    index_value: Decimal | None = None
    change: Decimal | None = None
    change_pct: Decimal | None = None
    cum_vol: int | None = None
    cum_val: Decimal | None = None
    advances: int | None = None
    declines: int | None = None
    unchanged: int | None = None
    ceilings: int | None = None
    floors: int | None = None
    session_state: str | None = None
    quality_flags: list[str] = Field(default_factory=list)


class FutureSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exchange_ts: datetime
    recv_ts: datetime
    symbol: str
    provider: str = "NEO"
    session_date: date
    ts_source: TsSource
    payload_hash: bytes
    bronze_ref: str | None = None
    underlying: str | None = None
    last_px: Decimal | None = None
    cum_vol: int | None = None
    cum_val: Decimal | None = None  # totalTradingValue (VND = contracts×points×multiplier)
    open_interest: int | None = None
    bid_px_1: Decimal | None = None
    bid_qty_1: int | None = None
    ask_px_1: Decimal | None = None
    ask_qty_1: int | None = None
    quality_flags: list[str] = Field(default_factory=list)


class DailyBar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    session_date: date
    provider: str = "SSI"
    open_px: Decimal | None = None
    high_px: Decimal | None = None
    low_px: Decimal | None = None
    close_px: Decimal | None = None
    volume: int | None = None
    value_vnd: Decimal | None = None
    foreign_buy_val: Decimal | None = None
    foreign_sell_val: Decimal | None = None
    foreign_net_val: Decimal | None = None
    meta: dict[str, object] | None = None
    fetched_at: datetime | None = None  # provider fetch time (bronze recv_ts)
