"""F003 foreign seed (NEO_FIELDS §5.13), futures foreign×mult, PARTIAL."""

from __future__ import annotations

from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.bars.builder import BarBuilder
from undercurrent.bars.flags import slot_quality_flags
from undercurrent.bars.instruments import spec_for_symbol
from undercurrent.market_rules.loader import load_market_rules
from undercurrent.market_rules.rules import is_continuous_phase, session_phase_at
from undercurrent.providers.neo.decode import DecodeSuccess, decode_frame
from undercurrent.providers.neo.mapper import map_stock_info_foreign
from undercurrent.store.bronze_reader import iter_bronze_merged
from undercurrent.store.pipeline import run_pipeline

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
DAY = date(2026, 11, 16)
FIXTURE = Path("tests/fixtures/neo/bronze_slice_2026-11-16")
RULES = load_market_rules("configs/market_rules.yaml")


def _run_builder(symbols: list[str]) -> BarBuilder:
    specs = {
        s: spec_for_symbol(s, last_px=2000.0 if s.startswith("41") else 21100.0, config=RULES)
        for s in symbols
    }
    builder = BarBuilder(
        session_date=DAY,
        universe=list(symbols),
        bar_seconds=[60],
        feed_gap_sec=60,
        symbol_specs=specs,
        market_rules=RULES,
    )
    last_ts: datetime | None = None

    def on_accepted(**kwargs: Any) -> None:
        nonlocal last_ts
        quote = kwargs.get("quote")
        foreign = kwargs.get("foreign")
        future = kwargs.get("future")
        fb = getattr(foreign, "cum_buy_vol", None) if foreign is not None else None
        fs = getattr(foreign, "cum_sell_vol", None) if foreign is not None else None
        if quote is not None and quote.symbol in builder._sym:
            clock_ph = session_phase_at("HOSE", quote.recv_ts, config=RULES)
            builder.on_quote(
                symbol=quote.symbol,
                ts=quote.recv_ts,
                cum_vol=quote.cum_vol,
                cum_val=float(quote.cum_val) if quote.cum_val is not None else None,
                f_buy_vol=fb,
                f_sell_vol=fs,
                last_px=float(quote.last_px) if quote.last_px is not None else None,
                quote=quote,
                phase_cont=is_continuous_phase(clock_ph, config=RULES),
            )
            last_ts = quote.recv_ts
        if future is not None and future.symbol in builder._sym:
            clock_ph = session_phase_at("FU", future.recv_ts, config=RULES)
            builder.on_quote(
                symbol=future.symbol,
                ts=future.recv_ts,
                cum_vol=future.cum_vol,
                cum_val=float(future.cum_val) if future.cum_val is not None else None,
                f_buy_vol=fb,
                f_sell_vol=fs,
                last_px=float(future.last_px) if future.last_px is not None else None,
                quote=future,
                open_interest=future.open_interest,
                phase_cont=is_continuous_phase(clock_ph, config=RULES),
            )
            last_ts = future.recv_ts

    code, _, _ = run_pipeline(
        session_date="2026-11-16",
        bronze_root=FIXTURE,
        provider="NEO",
        dry_run=True,
        bars_enabled=True,
        on_accepted=on_accepted,
    )
    assert code == 0 and last_ts is not None
    builder.finish(last_ts)
    return builder


def test_foreign_recon_seed_plus_bars_eq_last_cum() -> None:
    """Σ CONT bar foreign volume + seed == last session cumulative, per side."""
    last_buy = last_sell = None
    for rec in iter_bronze_merged(FIXTURE, "2026-11-16", provider="NEO"):
        if not isinstance(rec.payload, (bytes, bytearray)):
            continue
        result = decode_frame(bytes(rec.payload))
        if not isinstance(result, DecodeSuccess) or result.topic != "stockInfo":
            continue
        if str(result.fields.get("symbol") or "") != "HPG":
            continue
        snap = map_stock_info_foreign(
            result.fields,
            recv_ts=rec.recv_ts,
            raw=bytes(rec.payload),
            bronze_ref="t:0",
        )
        if snap.cum_buy_vol is not None:
            last_buy = snap.cum_buy_vol
        if snap.cum_sell_vol is not None:
            last_sell = snap.cum_sell_vol

    assert last_buy is not None and last_sell is not None
    builder = _run_builder(["HPG"])
    st = builder._sym["HPG"]
    assert st.foreign_seeded
    seed_buy = int(st.foreign_seed_buy or 0)
    seed_sell = int(st.foreign_seed_sell or 0)
    sum_buy = sum(
        int(r.f_buy_vol or 0) for r in builder.closed if r.symbol == "HPG" and r.bar_sec == 60
    )
    sum_sell = sum(
        int(r.f_sell_vol or 0) for r in builder.closed if r.symbol == "HPG" and r.bar_sec == 60
    )
    assert sum_buy + seed_buy == last_buy
    assert sum_sell + seed_sell == last_sell
    assert any(i.issue_type == "FOREIGN_SEED_LATE" for i in builder.dq_issues)
    assert any("FOREIGN_SEED" in r.quality_flags for r in builder.closed if r.symbol == "HPG")


def test_hpg_0917_f_buy_not_seed_as_flow() -> None:
    """HPG 09:17 must not book late seed as flow (≪ 29,007 × 21,150 = 613,498,050)."""
    builder = _run_builder(["HPG"])
    bar_0917 = next(
        (
            r
            for r in builder.closed
            if r.symbol == "HPG"
            and r.bar_sec == 60
            and r.bar_end.astimezone(HCM).time() == time(9, 17)
        ),
        None,
    )
    assert bar_0917 is not None
    # Must be ≪ 29,007 × 21,150 (= seed wrongly booked as flow)
    assert (bar_0917.f_buy_val or 0) < 613_498_050
    assert (bar_0917.f_buy_val or 0) < 1_000_000


def test_2_futures_foreign_f_buy_val_after_0900() -> None:
    """41I1GB000: feed foreign; post-seed f_buy_val > 0 after 09:00."""
    builder = _run_builder(["41I1GB000"])
    after = [
        r
        for r in builder.closed
        if r.symbol == "41I1GB000"
        and r.bar_sec == 60
        and r.bar_end.astimezone(HCM) > datetime(2026, 11, 16, 9, 0, tzinfo=HCM)
    ]
    assert any((r.f_buy_val or 0) > 0 for r in after)
    assert any(i.issue_type == "FOREIGN_SEED_LATE" for i in builder.dq_issues)


def test_3_partial_flag_on_flushed_open_bar() -> None:
    """Bar window past last event → PARTIAL; baselines exclude PARTIAL in SQL filters."""
    from undercurrent.bars import baseline as bl

    src = Path(bl.__file__).read_text(encoding="utf-8")
    assert "PARTIAL" in src

    builder = _run_builder(["HPG"])
    partials = [r for r in builder.closed if "PARTIAL" in r.quality_flags]
    assert partials


def test_partial_flag_helper() -> None:
    assert "PARTIAL" in slot_quality_flags(
        ever_seen=True, had_trade=True, feed_gap=False, partial=True
    )
