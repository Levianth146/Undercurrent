"""Insight-layer invariants — verb≡amount, subset, ratios (r19a9)."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from undercurrent.api.insight.batch import batch_conclusion, bucket_label, human_run_label
from undercurrent.api.insight.direction import (
    assert_verb_matches_amount,
    class_direction,
    explain_alert_direction,
    signed_window_amount,
)
from undercurrent.api.insight.foreign import foreign_insight
from undercurrent.api.insight.pretrade import pretrade_insight
from undercurrent.api.quick_read import book_quick_read, foreign_quick_read

_CLASS_CODES = [
    "STEALTH_ACCUMULATION",
    "AGGRESSIVE_ACCUMULATION",
    "STEALTH_DISTRIBUTION",
    "AGGRESSIVE_DISTRIBUTION",
]


@given(
    s_pos=st.floats(min_value=0, max_value=80, allow_nan=False, allow_infinity=False),
    s_neg=st.floats(min_value=0, max_value=80, allow_nan=False, allow_infinity=False),
    window=st.floats(min_value=-1e11, max_value=1e11, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=60)
def test_verb_sign_equals_amount_sign(
    s_pos: float, s_neg: float, window: float
) -> None:
    """Invariant B: verb sign == amount sign for every alert."""
    if abs(window) < 1e6 and max(s_pos, s_neg) < 3:
        return
    code = "AGGRESSIVE_ACCUMULATION" if s_pos >= s_neg else "AGGRESSIVE_DISTRIBUTION"
    ex = {
        "s_pos": s_pos,
        "s_neg": s_neg,
        "h": 4.0,
        "window_dnfv_vnd": window if abs(window) >= 1e6 else None,
        "window_min": 12,
    }
    amt = signed_window_amount(ex, s_pos=s_pos, s_neg=s_neg)
    if amt is None or amt == 0:
        return
    line = explain_alert_direction(
        symbol="X", class_code=code, explanation=ex, lang="vi"
    )
    assert_verb_matches_amount(amt, line)


def test_vpb_sell_despite_accumulation_label() -> None:
    line = explain_alert_direction(
        symbol="VPB",
        class_code="AGGRESSIVE_ACCUMULATION",
        explanation={
            "s_pos": 8.07,
            "s_neg": 73.54,
            "h": 4.0,
            "dnfv_vnd": -3e7,
            "window_min": 25,
        },
        lang="vi",
    )
    assert "bán ròng" in line.split(";")[0]
    assert "3,68 tỷ" in line


def test_foreign_conclusion_by_cusum_not_tier() -> None:
    ranking = [
        {"symbol": "MBB", "class": "STEALTH_DISTRIBUTION", "s_pos": 0, "s_neg": 8.0},
        {"symbol": "LPB", "class": "AGGRESSIVE_DISTRIBUTION", "s_pos": 0, "s_neg": 150.0},
        {
            "symbol": "GAS",
            "class": None,
            "s_pos": 84.0,
            "s_neg": 0,
            "open_alerts": [{"alert_type": "STEALTH_ACCUMULATION"}],
        },
        {"symbol": "FPT", "class": "STEALTH_ACCUMULATION", "s_pos": 20.0, "s_neg": 0},
    ]
    pack = foreign_insight(ranking)
    assert "LPB" in pack["conclusion_vi"]
    assert "GAS" in pack["conclusion_vi"]
    assert "FPT" not in pack["conclusion_vi"] or pack["conclusion_vi"].index("GAS") < pack[
        "conclusion_vi"
    ].index("FPT")


def test_pretrade_depth_ratio_not_inverted() -> None:
    pack = pretrade_insight(
        {
            "Q": 41400,
            "Q_vis": 600,
            "minutes": 47,
            "rho": 0.1,
            "overall": "REJECT",
            "checks": [
                {
                    "name": "POST_TRADE_WEIGHT",
                    "severity": "REJECT",
                    "measured": 0.583,
                    "threshold": {"warn": 0.2, "reject": 0.3},
                }
            ],
        }
    )
    assert "×" in pack["conclusion_vi"]
    assert "không cho phép" not in pack["conclusion_vi"]


def test_book_counts_pull_only() -> None:
    out = book_quick_read(
        {
            "day_pull_count": 21,
            "day_reprice_count": 5,
            "day_pulls": [
                {
                    "kind": "PULL",
                    "symbol": "VIC",
                    "ts": "2026-11-19T09:59:00+07:00",
                    "details": {"net_cancel": 100},
                }
            ]
            * 21,
            "alerts": [],
        }
    )
    assert "21" in out["conclusion_vi"]


def test_batch_conclusion_coverage_and_bias_sign() -> None:
    text = batch_conclusion(
        bias=-52.5,
        coverage=0.28,
        buckets=[{"name": "≥25 % ADV", "bias_bps": -52.5}],
        lang="vi",
    )
    assert text is not None
    assert "28" in text


def test_bucket_label_pct_adv() -> None:
    assert "% ADV" in bucket_label("ADV_GE_25", lang="vi")
    assert bucket_label("[25%,∞)", lang="vi") == "≥25 % ADV"
    assert "0–1" in bucket_label("[0%,1%)", lang="vi") or "0–1 % ADV" == bucket_label(
        "[0%,1%)", lang="vi"
    )


def test_human_run_label_not_filename() -> None:
    label = human_run_label(
        {
            "run_id": "batch_accuracy-2026-11-16_2026-11-17-seed42",
            "date_from": "2026-11-16",
            "date_to": "2026-11-17",
            "seed": 42,
            "n_orders": 300,
        },
        lang="vi",
    )
    assert "batch_accuracy" not in label
    assert "seed" not in label.lower()
    assert "300 lệnh thử" in label


@given(data=st.data())
@settings(max_examples=30)
def test_foreign_named_symbols_are_classed(data: st.DataObject) -> None:
    import re

    n = data.draw(st.integers(min_value=1, max_value=8))
    ranking = []
    for i in range(n):
        use_class = data.draw(st.booleans())
        ranking.append(
            {
                "symbol": f"S{i}",
                "class": data.draw(st.sampled_from(_CLASS_CODES)) if use_class else "—",
                "s_pos": float(
                    data.draw(
                        st.floats(
                            min_value=0, max_value=20, allow_nan=False, allow_infinity=False
                        )
                    )
                ),
                "s_neg": float(
                    data.draw(
                        st.floats(
                            min_value=0, max_value=20, allow_nan=False, allow_infinity=False
                        )
                    )
                ),
            }
        )
    out = foreign_quick_read(ranking)
    classed = {
        str(r["symbol"])
        for r in ranking
        if class_direction(str(r.get("class"))) != "neutral"
    }
    for m in re.finditer(r"\*\*([A-Z0-9]+)\*\*", out["conclusion_vi"]):
        assert m.group(1) in classed
