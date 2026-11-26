"""Golden insight sentences for 2026-11-19 14:25 (r19a9 I)."""

from __future__ import annotations

from undercurrent.api.insight.book import book_insight
from undercurrent.api.insight.direction import (
    assert_verb_matches_amount,
    explain_alert_direction,
    signed_window_amount,
)
from undercurrent.api.insight.foreign import foreign_insight
from undercurrent.api.insight.pretrade import pretrade_insight
from undercurrent.api.insight.tca import order_detail_insight


def test_golden_vpb_verb_follows_amount() -> None:
    ex = {
        "s_pos": 8.07,
        "s_neg": 73.54,
        "h": 4.0,
        "dnfv_vnd": -32_960_000.0,
        "window_min": 25,
    }
    amt = signed_window_amount(ex, s_pos=8.07, s_neg=73.54)
    assert amt is not None and amt < 0
    line = explain_alert_direction(
        symbol="VPB",
        class_code="AGGRESSIVE_ACCUMULATION",
        explanation=ex,
        lang="vi",
    )
    assert line == (
        "VPB: lực bán của khối ngoại giảm so với nhịp thường "
        "(vẫn bán ròng 3,68 tỷ trong 25 phút qua); CUSUM 8,1 (ngưỡng 4)"
    )
    assert_verb_matches_amount(amt, line)


def test_golden_acb_cusum_wording() -> None:
    line = explain_alert_direction(
        symbol="ACB",
        class_code="AGGRESSIVE_DISTRIBUTION",
        explanation={
            "s_pos": 0.0,
            "s_neg": 147.0,
            "h": 4.0,
            "window_dnfv_vnd": -2.4e9,
            "window_min": 25,
        },
        lang="vi",
    )
    assert line == (
        "ACB: khối ngoại bán ròng 2,40 tỷ trong 25 phút qua; "
        "CUSUM 147,0 (ngưỡng 4)"
    )


def test_golden_foreign_conclusion_by_cusum() -> None:
    """Live 2026-11-19 14:25 — class only when open alert (VPB MIXED → no class)."""
    ranking = [
        {
            "symbol": "LPB",
            "class": "AGGRESSIVE_DISTRIBUTION",
            "s_pos": 0.0,
            "s_neg": 150.73,
            "session_nfv_vnd": -22.17e9,
            "open_alerts": [{"alert_type": "AGGRESSIVE_DISTRIBUTION"}],
        },
        {
            "symbol": "ACB",
            "class": "AGGRESSIVE_DISTRIBUTION",
            "s_pos": 0.0,
            "s_neg": 147.0,
            "session_nfv_vnd": -96.33e9,
            "open_alerts": [{"alert_type": "AGGRESSIVE_DISTRIBUTION"}],
        },
        {
            "symbol": "BID",
            "class": "AGGRESSIVE_ACCUMULATION",
            "s_pos": 46.23,
            "s_neg": 0.0,
            "session_nfv_vnd": -4.95e9,
            "open_alerts": [{"alert_type": "AGGRESSIVE_ACCUMULATION"}],
        },
        {
            "symbol": "VJC",
            "class": "STEALTH_ACCUMULATION",
            "s_pos": 9.8,
            "s_neg": 0.0,
            "session_nfv_vnd": 5.21e9,
            "open_alerts": [{"alert_type": "STEALTH_ACCUMULATION"}],
        },
        {
            "symbol": "VPB",
            "class": None,
            "s_pos": 8.45,
            "s_neg": 74.15,
            "open_alerts": [],
        },
        {
            "symbol": "GAS",
            "class": None,
            "s_pos": 84.49,
            "s_neg": 0.0,
            "open_alerts": [],
        },
    ]
    pack = foreign_insight(ranking)
    assert pack["conclusion_vi"] == (
        "Tín hiệu phân phối mạnh nhất: **LPB** (S− 150,7), **ACB** (S− 147,0); "
        "tích lũy: **BID** (S+ 46,2), **VJC** (S+ 9,8)."
    )
    assert pack["evidence_vi"] == (
        "**LPB** bán ròng 22,17 tỷ (Phân phối mạnh); "
        "**ACB** bán ròng 96,33 tỷ (Phân phối mạnh); "
        "**BID** Tích lũy mạnh — lực bán giảm so với nhịp thường "
        "(phiên vẫn bán ròng 4,95 tỷ); "
        "**VJC** mua ròng 5,21 tỷ (Tích lũy âm thầm)."
    )


def test_golden_book_trap_inclusive() -> None:
    pack = book_insight(
        {
            "day_pull_count": 13,
            "day_pulls": [
                {
                    "kind": "PULL",
                    "symbol": "VIC",
                    "event_id": 845,
                    "ts": "2026-11-19T09:59:00+07:00",
                    "details": {"net_cancel": 1000},
                }
            ],
            "alerts": [
                {
                    "alert_type": "LIQUIDITY_TRAP",
                    "symbol": "VIC",
                    "started_at": "2026-11-19T09:59:00+07:00",
                    "explanation": {
                        "side": "ASK",
                        "pull_count_5m": 3,
                        "pull_event_ids": [845, 857, 863],
                    },
                }
            ],
        }
    )
    assert pack["conclusion_vi"] == (
        "Bẫy thanh khoản **VIC** 09:59 phía bán: 3 lần rút trong 5 phút. "
        "13 lần rút đến lúc này, gồm 3 lần của bẫy."
    )
    # Trap cluster not re-listed in evidence
    assert "09:59" not in pack["evidence_vi"] or "VIC" not in pack["evidence_vi"]


def test_golden_pretrade_vic_bullets() -> None:
    pack = pretrade_insight(
        {
            "overall": "REJECT",
            "Q": 41700,
            "Q_vis": 600,
            "minutes": 47,
            "rho": 0.1,
            "checks": [
                {
                    "name": "POST_TRADE_WEIGHT",
                    "severity": "REJECT",
                    "measured": 0.4185,
                    "threshold": {"warn": 0.2, "reject": 0.3},
                },
                {
                    "name": "ORDER_NOTIONAL_MAX",
                    "severity": "WARN",
                    "measured": 10e9,
                    "threshold": {"warn": 5e9, "reject": 20e9},
                },
            ],
        }
    )
    assert pack["conclusion_vi"] == (
        "• Từ chối\n"
        "• tỷ trọng sau lệnh 41,9% > 30,0%\n"
        "• 10,00 tỷ > ngưỡng cảnh báo 5,00 tỷ; < trần từ chối 20,00 tỷ\n"
        "• lệnh ≈70× độ sâu hiển thị, cần ~47 phút ở ρ 0,10"
    )
    assert "không cho phép" not in pack["conclusion_vi"]


def test_golden_order_42_meaning() -> None:
    pack = order_detail_insight(
        {
            "IS_bps": 14.01,
            "filled_qty": 40300,
            "target_qty": 40300,
            "phantom_refused_qty": 19800,
            "duration_min": 60,
            "fee_vnd": 15e6,
            "open_loop_bias_note": "yes",
        },
        {"impact_bps": [16.18, 30.35]},
        order={"order_id": 42, "qty": 40300, "gate_overall": "PASS"},
        peer={
            "order_id": 43,
            "tca": {"IS_bps": 22.22},
            "pretrade": {"impact_bps": [16.29, 30.51]},
        },
    )
    assert pack["conclusion_vi"] == (
        "Chi phí thực hiện 14,01 bps — thấp hơn dải dự báo 16,18–30,35 bps. "
        "có thể do mô phỏng vòng hở lạc quan hoặc mô hình dự báo cao hơn thực tế. "
        "So với lệnh #43: lệnh này thấp hơn dải, lệnh kia trong dải."
    )
    assert pack["evidence_vi"].count("thanh khoản ảo") == 1


def test_golden_order_43_gate_note() -> None:
    pack = order_detail_insight(
        {
            "IS_bps": 22.22,
            "filled_qty": 41400,
            "target_qty": 41400,
            "phantom_refused_qty": 13800,
            "duration_min": 59,
            "fee_vnd": 15e6,
        },
        {"impact_bps": [16.29, 30.51], "overall": "REJECT"},
        order={
            "order_id": 43,
            "qty": 41400,
            "gate_overall": "PASS",
            "gate_recheck": "REJECT",
            "notes": "placed before weight-check fix",
        },
        peer={
            "order_id": 42,
            "tca": {"IS_bps": 14.01},
            "pretrade": {"impact_bps": [16.18, 30.35]},
        },
    )
    assert "trong dải" in pack["conclusion_vi"]
    assert "nhất quán với dự báo" in pack["conclusion_vi"]
    assert "Đạt lúc đặt · Từ chối khi kiểm tra lại" in pack["evidence_vi"]
    assert "thanh khoản ảo" in pack["evidence_vi"]
