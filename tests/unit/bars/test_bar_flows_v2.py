"""bars-v2 flows — Σ bar flows equals the change of the exchange running totals."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from undercurrent.bars.builder import BarBuilder, BarRow
from undercurrent.market_rules.rules import is_continuous_phase, load_market_rules, session_phase_at

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
DAY = date(2026, 11, 18)
FUT = "41I1GB000"
REAL = Path("tests/fixtures/bars/counter_dips_2026-11-18.jsonl")
RULES = load_market_rules("configs/market_rules.yaml")


def at(hms: str) -> datetime:
    return datetime.combine(DAY, time.fromisoformat(hms), tzinfo=HCM)


def build(frames: Sequence[dict], symbols: Sequence[str] = ("HPG",)) -> BarBuilder:
    builder = BarBuilder(
        session_date=DAY, universe=list(symbols), bar_seconds=[15, 60],
        feed_gap_sec=60, market_rules=RULES,
    )
    for f in frames:
        phase = session_phase_at(f.get("market", "HOSE"), f["ts"], config=RULES) or ""
        builder.on_quote(
            symbol=f.get("symbol", "HPG"), ts=f["ts"], cum_vol=f.get("cum_vol"),
            cum_val=f.get("cum_val"), f_buy_vol=f.get("f_buy_vol"),
            f_sell_vol=f.get("f_sell_vol"), last_px=f.get("last_px", 20_000.0),
            phase_cont=is_continuous_phase(phase, config=RULES),
        )
    builder.finish(frames[-1]["ts"])
    return builder


def frame(hms: str, vol: int | None, buy: int | None, sell: int | None = 0, **kw) -> dict:
    return {
        "ts": at(hms), "cum_vol": vol,
        "cum_val": None if vol is None else vol * 20_000.0,
        "f_buy_vol": buy, "f_sell_vol": sell, **kw,
    }


def bars(builder: BarBuilder, sec: int, symbol: str = "HPG") -> list[BarRow]:
    return [b for b in builder.closed if b.bar_sec == sec and b.symbol == symbol]


def total(rows: list[BarRow], column: str) -> float:
    return sum(getattr(r, column) or 0 for r in rows)


def test_dip_across_a_bar_boundary_keeps_both_bars() -> None:
    b = build([
        frame("09:14:00", 1000, 100),          # ATO: seed
        frame("09:15:05", 1500, 150),          # +500 vol, +50 buy
        frame("09:15:59.999", 1600, 140),      # buy counter dips: stale
        frame("09:16:00.004", 1600, 150),      # recovers in the next bar
        frame("09:16:30", 1700, 175),          # +25
    ])
    one = bars(b, 60)[:2]
    assert [r.f_buy_vol for r in one] == [50, 25]
    assert [r.vol for r in one] == [600, 100]
    assert [r.f_buy_val for r in one] == [50 * 20_000.0, 25 * 20_000.0]
    assert not any("CUM_RESET" in r.quality_flags for r in b.closed)
    assert total(bars(b, 15), "f_buy_vol") == total(bars(b, 60), "f_buy_vol") == 175 - 100


def test_lunch_publication_books_into_the_first_afternoon_bar() -> None:
    b = build([
        frame("09:00:00", 0, 0),
        frame("09:14:59", 800, 80),            # ATO volume: not a bar flow
        frame("11:29:30", 1000, 100),          # +200 / +20 in the 11:30 bar
        frame("11:30:20", 1100, 130),          # published during the break
        frame("13:00:10", 1150, 135),
    ])
    rows = {r.bar_end.time().isoformat(): r for r in bars(b, 60)}
    assert (rows["11:30:00"].vol, rows["11:30:00"].f_buy_vol) == (200, 20)
    assert (rows["13:01:00"].vol, rows["13:01:00"].f_buy_vol) == (150, 35)
    # FORMULAS §0.4: vol_b = cumvol(end_b) − cumvol(end_{b−1}); ATO is the seed
    assert total(bars(b, 60), "vol") == total(bars(b, 15), "vol") == 1150 - 800
    assert total(bars(b, 60), "f_buy_vol") == 135 - 80


def test_changes_after_the_last_continuous_frame_are_not_booked() -> None:
    b = build([
        frame("14:29:00", 1000, 100),
        frame("14:29:30", 1100, 110),
        frame("14:35:00", 2000, 400),          # ATC
    ])
    assert total(bars(b, 60), "vol") == 100 and total(bars(b, 60), "f_buy_vol") == 10


def test_real_reset_flags_the_bar_and_rebases() -> None:
    low = [frame(f"09:{17 + i // 6:02d}:{(i % 6) * 10:02d}", 3000 + i, i) for i in range(25)]
    b = build([frame("09:14:00", 1000, 500), frame("09:16:00.5", 2000, 600), *low,
               frame("09:30:00.5", 4000, 90)])
    flagged = [r for r in bars(b, 60) if "CUM_RESET" in r.quality_flags]
    assert len(flagged) == 1
    assert (flagged[0].vol, flagged[0].val, flagged[0].f_buy_val, flagged[0].f_buy_vol) == (
        None, None, None, None)
    # low frames 10 s apart: the 20th (index 19, 09:20:10) confirms. Its bar ends 09:21
    # and holds frames 18–23, so it is None; later bars add 90 − 23.
    assert flagged[0].bar_end == at("09:21:00")
    assert total([r for r in bars(b, 60) if r.bar_end > flagged[0].bar_end], "f_buy_vol") == 90 - 23
    [issue] = [i for i in b.dq_issues if i.issue_type == "CUM_RESET"]
    assert issue.symbol == "HPG" and issue.details["counter"] == "f_buy_vol"
    assert (issue.details["high_water"], issue.details["new_value"]) == (600, 19)


def test_foreign_flow_is_kept_when_total_volume_is_unknown() -> None:
    b = build([
        frame("09:14:00", None, 10), frame("09:15:10", None, 25), frame("09:16:10", 900, 30),
    ])
    assert total(bars(b, 60), "f_buy_vol") == 30 - 10


def _real_frames() -> list[dict]:
    out = []
    for line in REAL.read_text(encoding="utf-8").splitlines():
        f = json.loads(line)
        f["ts"] = datetime.fromisoformat(f["ts"])
        f["cum_val"] = None if f["cum_val"] is None else float(f["cum_val"])
        out.append(f)
    return out


@pytest.mark.parametrize("symbol", sorted({f["symbol"] for f in _real_frames()}))
def test_real_dips_bar_flows_equal_running_total_change(symbol: str) -> None:
    """Real 2026-11-18 frames around dips (all inside continuous trading)."""
    frames = [f for f in _real_frames() if f["symbol"] == symbol]
    builder = build(frames, symbols=(symbol,))
    dips = 0
    for column in ("f_buy_vol", "f_sell_vol", "cum_vol"):
        values = [f[column] for f in frames if f[column] is not None]
        dips += sum(1 for a, b in zip(values, values[1:], strict=False) if b < a)
        # the first frame seeds; the change is read straight from the raw values
        expected = values[-1] - values[0]
        bar_column = "vol" if column == "cum_vol" else column
        for sec in (15, 60):
            rows = bars(builder, sec, symbol)
            assert total(rows, bar_column) == expected, (column, sec)
            assert all(getattr(r, bar_column) is None or getattr(r, bar_column) >= 0 for r in rows)
    assert dips > 0, "fixture must contain a real dip"


def test_one_side_still_null_does_not_drop_the_other_side() -> None:
    """2026-11-18 GVR: foreignBuyVolume stays NULL while foreignSellVolume trades."""
    b = build([
        frame("09:14:00", 1000, None, None),
        frame("09:16:10", 1100, None, 6500),     # sell side appears: seed (§5.13)
        frame("09:17:10", 1200, None, 9000),     # +2500 sell, buy still unknown
        frame("09:18:10", 1300, 400, 9100),      # buy appears: seed; +100 sell
        frame("09:19:10", 1400, 700, 9100),      # +300 buy
    ])
    for sec in (15, 60):
        assert total(bars(b, sec), "f_sell_vol") == 9100 - 6500
        assert total(bars(b, sec), "f_buy_vol") == 700 - 400
        assert total(bars(b, sec), "f_sell_val") == (9100 - 6500) * 20_000.0
        assert total(bars(b, sec), "f_buy_val") == (700 - 400) * 20_000.0
