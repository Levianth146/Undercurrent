"""FORMULAS N/A — map decoded NEO fields → canonical models (NEO_FIELDS §2)."""

from __future__ import annotations

import hashlib
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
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


def round_dp(v: Any, places: int) -> Decimal | None:
    if v is None or v == "":
        return None
    q = Decimal(1).scaleb(-places)
    return Decimal(str(v)).quantize(q, rounding=ROUND_HALF_UP)


def _dec(v: Any) -> Decimal | None:
    if v is None or v == "":
        return None
    return Decimal(str(v))


def _intish(v: Any) -> int | None:
    if v is None or v == "":
        return None
    return int(Decimal(str(v)))


def parse_book_price(
    raw: Any,
    *,
    exchange: str,
    phase: str | None,
    field: str,
) -> tuple[Decimal | None, list[str], str | None]:
    """Return (price, quality_flags, dq_code).

    dq_code: None | AUCTION_OK | AUCTION_OR_MALFORMED | MALFORMED_FIELD
    Empty string "" → empty book level (NULL, no flag, no issue).
    """
    flags: list[str] = []
    if raw is None:
        return None, flags, None
    if isinstance(raw, str):
        if raw.strip() == "":
            return None, flags, None
        s = raw.strip().upper()
        if s in _AUCTION_TOKENS:
            if is_auction_phase(phase):
                return None, flags, "AUCTION_OK"
            return None, flags, "AUCTION_OR_MALFORMED"
        try:
            val = Decimal(raw)
        except Exception:
            flags.append(f"MALFORMED_FIELD:{field}")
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
) -> tuple[QuoteSnapshot, list[tuple[str, str]]]:
    """Return quote + list of (field, dq_code) for ATO/ATC outside auction."""
    symbol = str(fields["symbol"])
    flags: list[str] = []
    auction_events: list[tuple[str, str]] = []

    def px(key: str) -> Decimal | None:
        nonlocal flags
        p, f, code = parse_book_price(
            fields.get(key), exchange=exchange, phase=phase, field=key
        )
        flags.extend(f)
        if code == "AUCTION_OR_MALFORMED":
            flags.append(f"MALFORMED_FIELD:{key}")
            auction_events.append((key, code))
        return p

    bid1, f1, c1 = parse_book_price(
        fields.get("bidPrice1"), exchange=exchange, phase=phase, field="bidPrice1"
    )
    ask1, f2, c2 = parse_book_price(
        fields.get("askPrice1"), exchange=exchange, phase=phase, field="askPrice1"
    )
    flags.extend(f1)
    flags.extend(f2)
    if c1 == "AUCTION_OR_MALFORMED":
        flags.append("MALFORMED_FIELD:bidPrice1")
        auction_events.append(("bidPrice1", c1))
    if c2 == "AUCTION_OR_MALFORMED":
        flags.append("MALFORMED_FIELD:askPrice1")
        auction_events.append(("askPrice1", c2))

    last = fields.get("closePrice")
    last_px = round_to_tick(exchange, last) if last is not None else None

    quote = QuoteSnapshot(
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
        pct_change=round_dp(fields.get("percentPriceChange"), 2),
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
    return quote, auction_events


def _foreign_vol(fields: dict[str, Any], vol_key: str, val_key: str) -> int | None:
    """foreign*Volume; when omitted but foreign*Value is explicitly 0 → treat as 0."""
    vol = _intish(fields.get(vol_key))
    if vol is not None:
        return vol
    raw_val = fields.get(val_key)
    if raw_val is not None and float(raw_val) == 0.0:
        return 0
    return None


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
        cum_buy_vol=_foreign_vol(fields, "foreignBuyVolume", "foreignBuyValue"),
        cum_sell_vol=_foreign_vol(fields, "foreignSellVolume", "foreignSellValue"),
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
    bid1, _, _ = parse_book_price(
        fields.get("bidPrice1"), exchange="FUTURE", phase="CONT_AM", field="bidPrice1"
    )
    ask1, _, _ = parse_book_price(
        fields.get("askPrice1"), exchange="FUTURE", phase="CONT_AM", field="askPrice1"
    )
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
        cum_val=_dec(fields.get("totalTradingValue")),
        open_interest=open_interest,
        bid_px_1=bid1,
        bid_qty_1=_intish(fields.get("bidVol1")),
        ask_px_1=ask1,
        ask_qty_1=_intish(fields.get("askVol1")),
    )


def compose_market_info_exchange_ts(
    fields: dict[str, Any],
    *,
    recv_ts: datetime,
) -> tuple[datetime, str]:
    """dateString + indexTime in Asia/Ho_Chi_Minh → EXCHANGE; else recv_ts / RECV."""
    date_s = fields.get("dateString")
    time_s = fields.get("indexTime")
    if not date_s or not time_s:
        return recv_ts, "RECV"
    try:
        ds = str(date_s).strip()
        ts = str(time_s).strip()
        if "/" in ds:
            # DD/MM/YYYY
            d, m, y = ds.split("/")
            day = date(int(y), int(m), int(d))
        else:
            day = date.fromisoformat(ds[:10])
        parts = ts.split(":")
        hh, mm = int(parts[0]), int(parts[1])
        ss = int(parts[2]) if len(parts) > 2 else 0
        return datetime.combine(day, time(hh, mm, ss), tzinfo=HCM), "EXCHANGE"
    except (ValueError, TypeError, IndexError):
        return recv_ts, "RECV"


def map_market_info(
    fields: dict[str, Any],
    *,
    recv_ts: datetime,
    raw: bytes,
    bronze_ref: str,
    exchange_ts: datetime | None = None,
    ts_source: str | None = None,
) -> IndexSnapshot:
    symbol = str(fields.get("indexCode") or fields.get("symbol") or "UNKNOWN")
    if exchange_ts is None or ts_source is None:
        exchange_ts, ts_source = compose_market_info_exchange_ts(fields, recv_ts=recv_ts)
    change = round_dp(fields.get("indexChange"), 2)
    change_pct = round_dp(fields.get("indexPercentChange"), 2)
    return IndexSnapshot(
        exchange_ts=exchange_ts,
        recv_ts=recv_ts,
        symbol=symbol,
        session_date=_session_date(recv_ts),
        ts_source=ts_source,  # type: ignore[arg-type]
        payload_hash=payload_hash(raw),
        bronze_ref=bronze_ref,
        index_value=_dec(fields.get("indexValue")),
        change=change,
        change_pct=change_pct,
        cum_vol=_intish(fields.get("cumVolume")),
        cum_val=_dec(fields.get("cumValue")),
        advances=_intish(fields.get("advances")),
        declines=_intish(fields.get("declines")),
        unchanged=_intish(fields.get("unchanged")),
        session_state=str(fields["marketStatus"]) if fields.get("marketStatus") else None,
        quality_flags=[],
    )


# rest_snapshot kinds that carry fuStockDetail OI (data.content[].openInterest)
FUTURES_OI_KINDS = frozenset({"futures_oi", "futures_fallback", "futures"})


def is_futures_oi_snapshot(payload: dict[str, Any]) -> bool:
    """True for futures_oi / futures_fallback (and reconnect label ``futures``)."""
    return str(payload.get("kind") or "") in FUTURES_OI_KINDS


def iter_fu_stock_detail_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Unwrap rest_snapshot {kind, body:{data:{content:[...]}}} (and shallow variants)."""
    body = payload
    if isinstance(payload.get("body"), dict):
        body = payload["body"]
    data = body.get("data") if isinstance(body, dict) else None
    if isinstance(data, dict) and isinstance(data.get("content"), list):
        return [r for r in data["content"] if isinstance(r, dict)]
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(body, dict) and "openInterest" in body:
        return [body]
    if isinstance(payload, dict) and "openInterest" in payload:
        return [payload]
    return []


def extract_open_interest(fu_stock_detail: dict[str, Any]) -> int | None:
    """Pull openInterest from a single fuStockDetail row."""
    for key in ("openInterest", "open_interest", "OpenInterest"):
        if key in fu_stock_detail and fu_stock_detail[key] is not None:
            return _intish(fu_stock_detail[key])
    return None


def apply_rest_snapshot_oi(payload: dict[str, Any], *, recv_ts: datetime, state: Any) -> int:
    """Set OI for every symbol in unwrapped content. Returns rows with OI set.

    Accepts ``futures_oi`` exactly like ``futures_fallback`` (and reconnect ``futures``).
    Other kinds are ignored (0).
    """
    if not is_futures_oi_snapshot(payload):
        return 0
    n = 0
    for row in iter_fu_stock_detail_rows(payload):
        sym = str(row.get("symbol") or row.get("stockId") or "")
        oi = extract_open_interest(row)
        if sym and oi is not None:
            state.set_oi(sym, recv_ts, oi)
            n += 1
    return n
