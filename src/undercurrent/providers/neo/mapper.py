"""FORMULAS N/A — map decoded NEO fields → canonical models (NEO_FIELDS §2)."""

from __future__ import annotations

import hashlib
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.market_rules import is_auction_phase, round_to_tick
from undercurrent.normalize.models import (
    ForeignSnapshot,
    FutureSnapshot,
    IndexSnapshot,
    QuoteSnapshot,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")

_AUCTION_TOKENS = frozenset({"ATO", "ATC"})


def is_futures_symbol(symbol: str) -> bool:
    return bool(symbol) and symbol[0].isdigit()


def payload_hash(raw: bytes) -> bytes:
    return hashlib.sha256(raw).digest()


def _session_date(ts: datetime) -> date:
    local = ts.astimezone(HCM) if ts.tzinfo else ts.replace(tzinfo=HCM)
    return local.date()


def _dec(v: Any) -> Decimal | None:
    if v is None:
        return None
    return Decimal(str(v))


def _intish(v: Any) -> int | None:
    if v is None:
        return None
    return int(Decimal(str(v)))


def parse_book_price(
    raw: Any,
    *,
    exchange: str,
    phase: str | None,
) -> tuple[Decimal | None, list[str], str | None]:
    """Return (price, quality_flags, dq_code).

    dq_code: None | AUCTION_OK | AUCTION_CARRYOVER | MALFORMED_FIELD
    (caller applies grace for AUCTION_CARRYOVER).
    """
    flags: list[str] = []
    if raw is None:
        return None, flags, None
    if isinstance(raw, str):
        s = raw.strip().upper()
        if s in _AUCTION_TOKENS:
            if is_auction_phase(phase):
                return None, flags, "AUCTION_OK"
            return None, flags, "AUCTION_OR_MALFORMED"
        try:
            val = Decimal(raw)
        except Exception:
            flags.append("MALFORMED_FIELD:price")
            return None, flags, "MALFORMED_FIELD"
    else:
        val = Decimal(str(raw))
    rounded = round_to_tick(exchange, val)
    return rounded, flags, None


def map_stock_info_quote(
    fields: dict[str, Any],
    *,
    recv_ts: datetime,
    raw: bytes,
    bronze_ref: str,
    phase: str,
    exchange: str = "HOSE",
) -> QuoteSnapshot:
    symbol = str(fields["symbol"])
    flags: list[str] = []

    def px(key: str) -> Decimal | None:
        nonlocal flags
        p, f, code = parse_book_price(fields.get(key), exchange=exchange, phase=phase)
        flags.extend(f)
        if code == "AUCTION_OR_MALFORMED":
            flags.append(f"MALFORMED_FIELD:{key}")
        return p

    bid1, f1, c1 = parse_book_price(fields.get("bidPrice1"), exchange=exchange, phase=phase)
    ask1, f2, c2 = parse_book_price(fields.get("askPrice1"), exchange=exchange, phase=phase)
    flags.extend(f1)
    flags.extend(f2)
    if c1 == "AUCTION_OR_MALFORMED":
        flags.append("MALFORMED_FIELD:bidPrice1")
    if c2 == "AUCTION_OR_MALFORMED":
        flags.append("MALFORMED_FIELD:askPrice1")

    last = fields.get("closePrice")
    last_px = round_to_tick(exchange, last) if last is not None else None

    return QuoteSnapshot(
        exchange_ts=recv_ts,
        recv_ts=recv_ts,
        symbol=symbol,
        session_date=_session_date(recv_ts),
        phase=phase,
        ts_source="RECV",
        payload_hash=payload_hash(raw),
        bronze_ref=bronze_ref,
        last_px=last_px,
        last_vol=_intish(fields.get("closeVol")),
        cum_vol=_intish(fields.get("totalTradingVolume")),
        cum_val=_dec(fields.get("totalTradingValue")),
        open_px=round_to_tick(exchange, fields["openPrice"])
        if fields.get("openPrice") is not None
        else None,
        high_px=round_to_tick(exchange, fields["highPrice"])
        if fields.get("highPrice") is not None
        else None,
        low_px=round_to_tick(exchange, fields["lowPrice"])
        if fields.get("lowPrice") is not None
        else None,
        ref_px=_dec(fields.get("refPrice")),
        ceil_px=_dec(fields.get("ceilingPrice")),
        floor_px=round_to_tick(exchange, fields["floorPrice"])
        if fields.get("floorPrice") is not None
        else None,
        bid_px_1=bid1,
        bid_qty_1=_intish(fields.get("bidVol1")),
        bid_px_2=px("bidPrice2"),
        bid_qty_2=_intish(fields.get("bidVol2")),
        bid_px_3=px("bidPrice3"),
        bid_qty_3=_intish(fields.get("bidVol3")),
        ask_px_1=ask1,
        ask_qty_1=_intish(fields.get("askVol1")),
        ask_px_2=px("askPrice2"),
        ask_qty_2=_intish(fields.get("askVol2")),
        ask_px_3=px("askPrice3"),
        ask_qty_3=_intish(fields.get("askVol3")),
        quality_flags=flags,
    )


def map_stock_info_foreign(
    fields: dict[str, Any],
    *,
    recv_ts: datetime,
    raw: bytes,
    bronze_ref: str,
) -> ForeignSnapshot:
    return ForeignSnapshot(
        exchange_ts=recv_ts,
        recv_ts=recv_ts,
        symbol=str(fields["symbol"]),
        session_date=_session_date(recv_ts),
        ts_source="RECV",
        payload_hash=payload_hash(raw),
        bronze_ref=bronze_ref,
        cum_buy_vol=_intish(fields.get("foreignBuyVolume")),
        cum_sell_vol=_intish(fields.get("foreignSellVolume")),
        # Values stored as-is (may oscillate) — Module A must use volume deltas × price
        cum_buy_val=_dec(fields.get("foreignBuyValue")),
        cum_sell_val=_dec(fields.get("foreignSellValue")),
        room_remaining=_intish(fields.get("foreignRemain")),
        room_total=_intish(fields.get("foreignRoom")),
    )


def map_stock_info_future(
    fields: dict[str, Any],
    *,
    recv_ts: datetime,
    raw: bytes,
    bronze_ref: str,
    open_interest: int | None = None,
) -> FutureSnapshot:
    symbol = str(fields["symbol"])
    last = fields.get("closePrice")
    bid1, _, _ = parse_book_price(fields.get("bidPrice1"), exchange="FUTURE", phase="CONT_AM")
    ask1, _, _ = parse_book_price(fields.get("askPrice1"), exchange="FUTURE", phase="CONT_AM")
    return FutureSnapshot(
        exchange_ts=recv_ts,
        recv_ts=recv_ts,
        symbol=symbol,
        session_date=_session_date(recv_ts),
        ts_source="RECV",
        payload_hash=payload_hash(raw),
        bronze_ref=bronze_ref,
        last_px=round_to_tick("FUTURE", last) if last is not None else None,
        cum_vol=_intish(fields.get("totalTradingVolume")),
        open_interest=open_interest,
        bid_px_1=bid1,
        bid_qty_1=_intish(fields.get("bidVol1")),
        ask_px_1=ask1,
        ask_qty_1=_intish(fields.get("askVol1")),
    )


def map_market_info(
    fields: dict[str, Any],
    *,
    recv_ts: datetime,
    raw: bytes,
    bronze_ref: str,
    exchange_ts: datetime | None = None,
) -> IndexSnapshot:
    symbol = str(fields.get("indexCode") or fields.get("symbol") or "UNKNOWN")
    ts = exchange_ts or recv_ts
    src = "EXCHANGE" if exchange_ts is not None else "RECV"
    idx = fields.get("indexValue")
    return IndexSnapshot(
        exchange_ts=ts,
        recv_ts=recv_ts,
        symbol=symbol,
        session_date=_session_date(recv_ts),
        ts_source=src,  # type: ignore[arg-type]
        payload_hash=payload_hash(raw),
        bronze_ref=bronze_ref,
        index_value=_dec(idx),
        change_pct=_dec(fields.get("indexPercentChange")),
        cum_vol=_intish(fields.get("cumVolume")),
        cum_val=_dec(fields.get("cumValue")),
        advances=_intish(fields.get("advances")),
        declines=_intish(fields.get("declines")),
        unchanged=_intish(fields.get("unchanged")),
        session_state=str(fields["marketStatus"]) if fields.get("marketStatus") else None,
    )


def extract_open_interest(fu_stock_detail: dict[str, Any]) -> int | None:
    """Pull openInterest from a fuStockDetail REST body (bronze rest_snapshot)."""
    for key in ("openInterest", "open_interest", "OpenInterest"):
        if key in fu_stock_detail and fu_stock_detail[key] is not None:
            return _intish(fu_stock_detail[key])
    data = fu_stock_detail.get("data")
    if isinstance(data, dict):
        return extract_open_interest(data)
    return None
