"""F003 review fixes — one test per item (foreign, futures vol, ticks, phase grids, …)."""

from __future__ import annotations

import json
import threading
import time as time_module
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
import zstandard as zstd

from undercurrent.bars.builder import BarBuilder
from undercurrent.bars.grid import cont_bar_ends, read_conn_universe, resolve_universe
from undercurrent.bars.instruments import spec_for_symbol
from undercurrent.engine.main import run_engine
from undercurrent.market_rules.loader import load_market_rules
from undercurrent.normalize.models import ForeignSnapshot, FutureSnapshot, QuoteSnapshot
from undercurrent.providers.neo.mapper import map_stock_info_foreign
from undercurrent.store.pipeline import run_pipeline

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
DAY = date(2026, 11, 16)
FIXTURE = Path("tests/fixtures/neo/bronze_slice_2026-11-16")
RULES = load_market_rules("configs/market_rules.yaml")


def _quote(
    *,
    symbol: str,
    ts: datetime,
    cum_vol: int,
    cum_val: float,
    last_px: float,
    bid: float,
    ask: float,
    phase: str = "CONT_AM",
) -> QuoteSnapshot:
    return QuoteSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        symbol=symbol,
        session_date=DAY,
        phase=phase,
        ts_source="RECV",
        payload_hash=b"q" + symbol.encode()[:6].ljust(6, b"0"),
        last_px=Decimal(str(last_px)),
        cum_vol=cum_vol,
        cum_val=Decimal(str(cum_val)),
        bid_px_1=Decimal(str(bid)),
        bid_qty_1=100,
        ask_px_1=Decimal(str(ask)),
        ask_qty_1=100,
    )


def _foreign(*, symbol: str, ts: datetime, buy: int, sell: int) -> ForeignSnapshot:
    return ForeignSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        symbol=symbol,
        session_date=DAY,
        ts_source="RECV",
        payload_hash=b"f" + symbol.encode()[:6].ljust(6, b"0"),
        cum_buy_vol=buy,
        cum_sell_vol=sell,
    )


def test_1_foreign_flow_hpg_after_0916_f_buy_val() -> None:
    """Item 1 — same-frame foreign Δvol × VWAP into bars; HPG after 09:16 → f_buy_val > 0."""
    builder = BarBuilder(
        session_date=DAY,
        universe=["HPG"],
        bar_seconds=[60],
        feed_gap_sec=60,
        symbol_specs={"HPG": spec_for_symbol("HPG", last_px=21150, config=RULES)},
        market_rules=RULES,
    )
    t0 = datetime(2026, 11, 16, 9, 16, 10, tzinfo=HCM)
    t1 = datetime(2026, 11, 16, 9, 16, 40, tzinfo=HCM)
    t2 = datetime(2026, 11, 16, 9, 17, 5, tzinfo=HCM)
    q0 = _quote(
        symbol="HPG",
        ts=t0,
        cum_vol=1000,
        cum_val=21_150_000,
        last_px=21150,
        bid=21100,
        ask=21150,
    )
    q1 = _quote(
        symbol="HPG",
        ts=t1,
        cum_vol=1100,
        cum_val=23_265_000,
        last_px=21150,
        bid=21100,
        ask=21150,
    )
    builder.on_quote(
        symbol="HPG",
        ts=t0,
        cum_vol=q0.cum_vol,
        cum_val=float(q0.cum_val or 0),
        f_buy_vol=10,
        f_sell_vol=5,
        last_px=21150,
        quote=q0,
        phase_cont=True,
    )
    builder.on_quote(
        symbol="HPG",
        ts=t1,
        cum_vol=q1.cum_vol,
        cum_val=float(q1.cum_val or 0),
        f_buy_vol=12,
        f_sell_vol=5,
        last_px=21150,
        quote=q1,
        phase_cont=True,
    )
    builder.finish(t2)
    after = [
        r
        for r in builder.closed
        if r.symbol == "HPG" and r.bar_end.astimezone(HCM).time() > time(9, 16)
    ]
    assert after
    assert any((r.f_buy_val or 0) > 0 for r in after)


def test_1b_fixture_hpg_foreign_seed_not_flow() -> None:
    """Fixture: first non-NULL foreign is seed (FOREIGN_SEED); not booked as f_buy_val."""
    from undercurrent.bars.builder import BarBuilder as BB
    from undercurrent.bars.instruments import spec_for_symbol as sfs
    from undercurrent.market_rules.rules import is_continuous_phase, session_phase_at

    rules = RULES
    builder = BB(
        session_date=DAY,
        universe=["HPG"],
        bar_seconds=[60],
        feed_gap_sec=60,
        symbol_specs={"HPG": sfs("HPG", last_px=21100, config=rules)},
        market_rules=rules,
    )
    last_ts = None

    def on_accepted(**kwargs: Any) -> None:
        nonlocal last_ts
        quote = kwargs.get("quote")
        foreign = kwargs.get("foreign")
        if quote is None or quote.symbol != "HPG":
            return
        fb = getattr(foreign, "cum_buy_vol", None) if foreign is not None else None
        fs = getattr(foreign, "cum_sell_vol", None) if foreign is not None else None
        clock_ph = session_phase_at("HOSE", quote.recv_ts, config=rules)
        builder.on_quote(
            symbol=quote.symbol,
            ts=quote.recv_ts,
            cum_vol=quote.cum_vol,
            cum_val=float(quote.cum_val) if quote.cum_val is not None else None,
            f_buy_vol=fb,
            f_sell_vol=fs,
            last_px=float(quote.last_px) if quote.last_px is not None else None,
            quote=quote,
            phase_cont=is_continuous_phase(clock_ph, config=rules),
        )
        last_ts = quote.recv_ts

    code, _state, _ = run_pipeline(
        session_date="2026-11-16",
        bronze_root=FIXTURE,
        provider="NEO",
        dry_run=True,
        bars_enabled=True,
        on_accepted=on_accepted,
    )
    assert code == 0
    assert last_ts is not None
    builder.finish(last_ts)
    assert builder._sym["HPG"].foreign_seeded
    assert any(i.issue_type == "FOREIGN_SEED_LATE" for i in builder.dq_issues)
    # Fixture foreign flat after seed → no post-seed flow; seed must not inflate bars
    assert all((r.f_buy_val or 0) < 613_498_050 for r in builder.closed if r.symbol == "HPG")


def test_2_futures_volume_mapped_and_positive() -> None:
    """Item 2 — futures cum_vol/cum_val from totalTrading*; 41I1GB000 bars have vol > 0."""
    fut = FutureSnapshot(
        exchange_ts=datetime(2026, 11, 16, 9, 14, 55, tzinfo=HCM),
        recv_ts=datetime(2026, 11, 16, 9, 14, 55, tzinfo=HCM),
        symbol="41I1GB000",
        session_date=DAY,
        ts_source="RECV",
        payload_hash=b"future01",
        last_px=Decimal("1847.5"),
        cum_vol=12523,
        cum_val=Decimal("2312804550000"),
        bid_px_1=Decimal("1847.4"),
        bid_qty_1=10,
        ask_px_1=Decimal("1847.5"),
        ask_qty_1=10,
    )
    assert fut.cum_vol == 12523
    assert fut.cum_val is not None

    class A:
        date = "2026-11-16"
        mode = "REPLAY"
        speed = 0
        bronze_root = str(FIXTURE)
        bars = True
        config = None
        dry_run = True

    with patch("undercurrent.engine.main.time.sleep"):
        # Collect via a second pipeline pass asserting positive futures bar vol
        from undercurrent.bars.builder import BarBuilder as BB
        from undercurrent.bars.instruments import spec_for_symbol as sfs
        from undercurrent.market_rules.rules import is_continuous_phase, session_phase_at

        rules = RULES
        sp = sfs("41I1GB000", last_px=1847.5, config=rules)
        builder = BB(
            session_date=DAY,
            universe=["41I1GB000"],
            bar_seconds=[60],
            feed_gap_sec=60,
            symbol_specs={"41I1GB000": sp},
            market_rules=rules,
        )
        last_ts = None

        def on_accepted(**kwargs: Any) -> None:
            nonlocal last_ts
            future = kwargs.get("future")
            if future is None or future.symbol != "41I1GB000":
                return
            clock_ph = session_phase_at("FU", future.recv_ts, config=rules)
            builder.on_quote(
                symbol=future.symbol,
                ts=future.recv_ts,
                cum_vol=future.cum_vol,
                cum_val=float(future.cum_val) if future.cum_val is not None else None,
                f_buy_vol=None,
                f_sell_vol=None,
                last_px=float(future.last_px) if future.last_px is not None else None,
                quote=future,
                open_interest=future.open_interest,
                phase_cont=is_continuous_phase(clock_ph, config=rules),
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
        assert any((r.vol or 0) > 0 for r in builder.closed if r.symbol == "41I1GB000")


def test_3_instrument_aware_tick_and_spread() -> None:
    """Item 3 — futures tick 0.1 / multiplier 100k; spread_ticks ≈ 1–3 not 0.002."""
    fu = spec_for_symbol("41I1GB000", last_px=1847.5, config=RULES)
    eq = spec_for_symbol("HPG", last_px=21150, config=RULES)
    assert fu.tick == pytest.approx(0.1)
    assert fu.multiplier == pytest.approx(100_000)
    assert eq.tick == pytest.approx(50.0)  # HOSE 10k–50k band
    assert eq.multiplier == pytest.approx(1.0)

    builder = BarBuilder(
        session_date=DAY,
        universe=["41I1GB000"],
        bar_seconds=[60],
        feed_gap_sec=60,
        symbol_specs={"41I1GB000": fu},
        market_rules=RULES,
    )
    t0 = datetime(2026, 11, 16, 9, 10, 0, tzinfo=HCM)
    t1 = datetime(2026, 11, 16, 9, 10, 30, tzinfo=HCM)
    t2 = datetime(2026, 11, 16, 9, 11, 0, tzinfo=HCM)
    q0 = FutureSnapshot(
        exchange_ts=t0,
        recv_ts=t0,
        symbol="41I1GB000",
        session_date=DAY,
        ts_source="RECV",
        payload_hash=b"fut0001",
        last_px=Decimal("1847.5"),
        cum_vol=100,
        cum_val=Decimal("18475000000"),
        bid_px_1=Decimal("1847.5"),
        bid_qty_1=5,
        ask_px_1=Decimal("1847.7"),
        ask_qty_1=5,
    )
    q1 = FutureSnapshot(
        exchange_ts=t1,
        recv_ts=t1,
        symbol="41I1GB000",
        session_date=DAY,
        ts_source="RECV",
        payload_hash=b"fut0002",
        last_px=Decimal("1847.6"),
        cum_vol=110,
        cum_val=Decimal("20323600000"),
        bid_px_1=Decimal("1847.5"),
        bid_qty_1=5,
        ask_px_1=Decimal("1847.7"),
        ask_qty_1=5,
    )
    for q in (q0, q1):
        builder.on_quote(
            symbol=q.symbol,
            ts=q.recv_ts,
            cum_vol=q.cum_vol,
            cum_val=float(q.cum_val or 0),
            f_buy_vol=None,
            f_sell_vol=None,
            last_px=float(q.last_px or 0),
            quote=q,
            phase_cont=True,
        )
    builder.finish(t2)
    spreads = [r.spread_ticks_twa for r in builder.closed if r.spread_ticks_twa is not None]
    assert spreads
    assert all(1.0 <= s <= 3.0 for s in spreads)


def test_4_phase_per_market_dual_grids() -> None:
    """Item 4 — FU CONT from 09:00; HOSE from 09:15; one grid per market."""
    hose = cont_bar_ends(DAY, bar_sec=60, market="HOSE")
    fu = cont_bar_ends(DAY, bar_sec=60, market="FU")
    assert hose[0].astimezone(HCM).strftime("%H:%M:%S") == "09:16:00"
    assert fu[0].astimezone(HCM).strftime("%H:%M:%S") == "09:01:00"
    builder = BarBuilder(
        session_date=DAY,
        universe=["HPG", "41I1GB000"],
        bar_seconds=[60],
        feed_gap_sec=60,
        symbol_specs={
            "HPG": spec_for_symbol("HPG", last_px=21100, config=RULES),
            "41I1GB000": spec_for_symbol("41I1GB000", last_px=1847.5, config=RULES),
        },
        market_rules=RULES,
    )
    assert ("HOSE", 60) in builder._grids
    assert ("FU", 60) in builder._grids


def test_5_on_accepted_current_frame_only() -> None:
    """Item 5 — on_accepted receives this-frame snapshots; n_snapshots counts accepted frames."""
    seen: list[tuple[Any, Any, Any]] = []

    def on_accepted(**kwargs: Any) -> None:
        q, fo, fu = kwargs.get("quote"), kwargs.get("foreign"), kwargs.get("future")
        # Must be single objects or None — never lists
        assert q is None or not isinstance(q, list)
        assert fo is None or not isinstance(fo, list)
        assert fu is None or not isinstance(fu, list)
        if q is not None or fu is not None:
            seen.append((q, fo, fu))

    code, _, _ = run_pipeline(
        session_date="2026-11-16",
        bronze_root=FIXTURE,
        provider="NEO",
        dry_run=True,
        bars_enabled=True,
        on_accepted=on_accepted,
    )
    assert code == 0
    assert seen
    # Same-frame equity: foreign accompanies quote when present
    hpg_with_fo = [
        x for x in seen if x[0] is not None and x[0].symbol == "HPG" and x[1] is not None
    ]
    assert hpg_with_fo


def test_6_streaming_no_list_records() -> None:
    """Item 6 — paced iterator; no list(records) materialization in engine."""
    import undercurrent.engine.main as eng

    src = Path(eng.__file__).read_text(encoding="utf-8")
    assert "list(records)" not in src
    assert "iter_bronze_merged" in src
    assert "_paced_records" in src


def test_7_speed_sleep_before_process(capsys: pytest.CaptureFixture[str]) -> None:
    """Item 7 — SPEED sleeps Δevent/SPEED before each event; hash invariant across speeds."""

    class A:
        date = "2026-11-16"
        mode = "REPLAY"
        speed = 0
        bronze_root = str(FIXTURE)
        bars = True
        config = None
        dry_run = True
        modules = "bars"

    sleeps: list[float] = []
    test_thread = threading.get_ident()
    real_sleep = time_module.sleep

    def fake_sleep(sec: float) -> None:
        # The patch is process-wide: leave other threads (sentry.monitor) alone.
        if threading.get_ident() != test_thread:
            real_sleep(sec)
            return
        sleeps.append(sec)

    with patch("undercurrent.engine.main.time.sleep", side_effect=fake_sleep):
        a0 = A()
        a0.speed = 0
        run_engine(a0)  # type: ignore[arg-type]
        out0 = capsys.readouterr().out
        assert sleeps == []
        a10 = A()
        a10.speed = 10
        run_engine(a10)  # type: ignore[arg-type]
        out10 = capsys.readouterr().out
    assert sleeps  # SPEED=10 paces
    h0 = [x for x in out0.split() if x.startswith("bars_hash=")][0]
    h10 = [x for x in out10.split() if x.startswith("bars_hash=")][0]
    assert h0 == h10


def test_8_universe_from_conn_or_inferred(tmp_path: Path) -> None:
    """Item 8 — full `_conn` universe preferred; else inferred + UNIVERSE_INFERRED."""
    # Fixture has no event=universe → None → inferred path
    assert read_conn_universe(FIXTURE, "2026-11-16") is None
    u, src = resolve_universe(
        conn_universe=None, inferred_symbols={"HPG", "41I1GB000"}, extra_equities=[]
    )
    assert src == "INFERRED"
    assert "HPG" in u

    # Write a synthetic _conn universe into a tiny bronze tree
    day = tmp_path / "2026-11-16" / "NEO"
    day.mkdir(parents=True)
    detail = {
        "equities": ["HPG", "SSI"],
        "futures": ["41I1GB000"],
        "indices": ["VN30"],
        "source": "NEO",
    }
    line = json.dumps(
        {
            "provider": "NEO",
            "topic": "_conn",
            "recv_ts": "2026-11-16T08:00:00+07:00",
            "session_date": "2026-11-16",
            "seq": 1,
            "encoding": "json",
            "payload_json": {"event": "universe", "detail": detail},
        }
    ).encode()
    cctx = zstd.ZstdCompressor()
    (day / "_conn-08.jsonl.zst").write_bytes(cctx.compress(line + b"\n"))
    got = read_conn_universe(tmp_path, "2026-11-16")
    assert got is not None
    assert got["equities"] == ["HPG", "SSI"]
    u2, src2 = resolve_universe(
        conn_universe=list(got["equities"]) + list(got["futures"]),
        inferred_symbols=set(),
        extra_equities=[],
    )
    assert src2 == "CONN_UNIVERSE"
    assert u2[0] == "HPG"


def test_foreign_null_stays_unknown() -> None:
    """NEO_FIELDS §5.13 — omitted foreignBuyVolume is NULL/unknown, never coerced to 0."""
    raw = b"x"
    snap = map_stock_info_foreign(
        {
            "symbol": "HPG",
            "foreignBuyValue": 0.0,
            "foreignSellValue": 0.0,
        },
        recv_ts=datetime(2026, 11, 16, 9, 15, tzinfo=HCM),
        raw=raw,
        bronze_ref="t:1",
    )
    assert snap.cum_buy_vol is None
    assert snap.cum_sell_vol is None
