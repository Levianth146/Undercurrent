"""CORPORATE_ACTION_REBASE detection (pure). Numbers from the FPT 2026-11-27 refetch."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from undercurrent.dq.corporate_action import (
    CloseChange,
    PricePoint,
    basis_breaks,
    detect_rebases,
    load_thresholds,
    reference_gap,
)

TH = load_thresholds()
Q = Decimal("0.01")


def _chg(day: int, old: str, new: str, *, vol: int = 100, new_vol: int = 100) -> CloseChange:
    return CloseChange(
        symbol="FPT",
        session_date=date(2026, 11, day),
        old_close=Decimal(old),
        new_close=Decimal(new),
        old_volume=vol,
        new_volume=new_vol,
        old_value=Decimal(1),
        new_value=Decimal(1),
    )


def test_fpt_constant_factor_is_a_rebase() -> None:
    # 43987.50/45000 = 0.977500; 45795.88/46850 = 0.9775001; 43498.75/44500 = 0.9775
    found = detect_rebases(
        [_chg(20, "45000", "43987.50"), _chg(23, "46850", "45795.88"),
         _chg(26, "44500", "43498.75")],
        TH,
    )
    assert len(found) == 1
    assert found[0].symbol == "FPT"
    assert abs(found[0].factor - 0.9775) < 1e-6
    assert found[0].dates == (date(2026, 11, 20), date(2026, 11, 23), date(2026, 11, 26))


def test_one_row_correction_is_not_a_rebase() -> None:
    assert detect_rebases([_chg(26, "44500", "43498.75")], TH) == []


def test_unrelated_factors_are_not_a_rebase() -> None:
    assert detect_rebases([_chg(20, "45000", "44000"), _chg(23, "46850", "46000")], TH) == []


def test_rows_whose_volume_changed_are_corrections_not_adjustments() -> None:
    rows = [_chg(20, "45000", "43987.50", new_vol=101), _chg(23, "46850", "45795.88", new_vol=9)]
    assert detect_rebases(rows, TH) == []


def test_factor_within_one_tenth_percent_is_ignored() -> None:
    # 44975/45000 = 0.99944 → |f−1| = 0.00056 ≤ 0.001
    assert detect_rebases([_chg(20, "45000", "44975"), _chg(23, "45000", "44975")], TH) == []


def test_reference_gap_flags_the_fpt_ex_date() -> None:
    # reference = 44600 − 1100 = 43500 vs previous close 44500 → 0.977528
    gap = reference_gap(
        prev_close=Decimal("44500"), close=Decimal("44600"), price_change=Decimal("1100"),
        tick=Decimal(50), thresholds=TH,
    )
    assert gap is not None and abs(gap - 43500 / 44500) < 1e-9


def test_reference_gap_ignores_one_tick_of_provider_noise() -> None:
    # SAB 2026-06-10: 47550 − 450 = 47100 vs 47150 → 0.106% < max(0.3%, 1.5 × 50/47150)
    assert reference_gap(
        prev_close=Decimal("47150"), close=Decimal("47550"), price_change=Decimal("450"),
        tick=Decimal(50), thresholds=TH,
    ) is None


def _pt(day: date, close: str, pct: str, exchange: str = "HOSE") -> PricePoint:
    return PricePoint(session_date=day, close=Decimal(close), change_pct=float(pct),
                      exchange=exchange)


def test_basis_break_finds_the_stitch_between_two_bases() -> None:
    # stored 43987.50/45700 = 0.962527; official 1 − 0.0153 = 0.9847 → factor 0.97748
    pts = [_pt(date(2026, 11, 19), "45700", "-2.66"), _pt(date(2026, 11, 20), "43987.50", "-1.53")]
    [(prev, day, factor)] = basis_breaks(pts, tick_for=lambda _e, _p: Decimal(50), thresholds=TH)
    assert (prev, day) == (date(2026, 11, 19), date(2026, 11, 20))
    assert abs(factor - 0.97748) < 1e-4


def test_basis_break_skips_upcom_where_reference_is_an_average_price() -> None:
    pts = [_pt(date(2025, 10, 13), "100", "0", "UPCOM"),
           _pt(date(2025, 10, 14), "90", "0", "HOSE")]
    assert basis_breaks(pts, tick_for=lambda _e, _p: Decimal("0.1"), thresholds=TH) == []


@given(
    closes=st.lists(st.integers(20_000, 90_000), min_size=3, max_size=30),
    factor=st.decimals(min_value=Decimal("0.5"), max_value=Decimal("0.99"), places=4),
)
def test_rescaling_a_whole_history_keeps_it_consistent_and_is_detected(closes, factor) -> None:
    """One constant factor: returns survive (no break); the overlap is a rebase."""
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(len(closes))]
    pts = []
    for i, c in enumerate(closes):
        pct = 0.0 if i == 0 else round((c / closes[i - 1] - 1) * 100, 2)
        pts.append(_pt(days[i], str((c * factor).quantize(Q)), str(pct)))
    assert basis_breaks(pts, tick_for=lambda _e, _p: Decimal(50), thresholds=TH) == []
    changes = [
        CloseChange("AAA", d, Decimal(c), (c * factor).quantize(Q), 1, 1, Decimal(1), Decimal(1))
        for d, c in zip(days, closes, strict=True)
    ]
    [found] = detect_rebases(changes, TH)
    assert len(found.dates) == len(closes)
    assert abs(found.factor - float(factor)) < 1e-5
