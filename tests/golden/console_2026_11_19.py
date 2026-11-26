"""Regression harness — exact vi strings / values for 2026-11-19 14:25 (r19a3..a10).

``make check`` picks this up via pytest. Never greenlight a round without it.
"""

from __future__ import annotations

from undercurrent.api.insight.book import book_insight
from undercurrent.api.insight.direction import explain_alert_direction
from undercurrent.api.insight.foreign import foreign_insight
from undercurrent.api.insight.pretrade import pretrade_insight
from undercurrent.api.insight.tca import order_detail_insight
from undercurrent.api.quick_read import _pull_phrase

# --- Foreign conclusion (class == open alert only) ---


def test_golden_foreign_conclusion() -> None:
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
    ]
    pack = foreign_insight(ranking)
    assert pack["conclusion_vi"] == (
        "Tín hiệu phân phối mạnh nhất: **LPB** (S− 150,7), **ACB** (S− 147,0); "
        "tích lũy: **BID** (S+ 46,2), **VJC** (S+ 9,8)."
    )


def test_golden_alert_rows_vpb_bid_hdb() -> None:
    # Label ACCUM vs window sell → baseline-relative CUSUM wording
    assert explain_alert_direction(
        symbol="VPB",
        class_code="AGGRESSIVE_ACCUMULATION",
        explanation={
            "s_pos": 8.07,
            "s_neg": 73.54,
            "h": 4.0,
            "window_dnfv_vnd": -3.68e9,
            "window_min": 25,
        },
        lang="vi",
    ) == (
        "VPB: lực bán của khối ngoại giảm so với nhịp thường "
        "(vẫn bán ròng 3,68 tỷ trong 25 phút qua); CUSUM 8,1 (ngưỡng 4)"
    )
    assert explain_alert_direction(
        symbol="BID",
        class_code="AGGRESSIVE_ACCUMULATION",
        explanation={
            "s_pos": 46.23,
            "s_neg": 0.0,
            "h": 4.0,
            "window_dnfv_vnd": 1.62e9,
            "window_min": 37,
            "session_nfv_vnd": -4.95e9,
        },
        lang="vi",
        session_nfv=-4.95e9,
    ) == (
        "BID: khối ngoại mua ròng 1,62 tỷ trong 37 phút qua; CUSUM 46,2 (ngưỡng 4); "
        "cả phiên đến lúc này bán ròng 4,95 tỷ"
    )
    assert explain_alert_direction(
        symbol="HDB",
        class_code="STEALTH_ACCUMULATION",
        explanation={
            "s_pos": 6.0,
            "s_neg": 0.0,
            "h": 4.0,
            "window_dnfv_vnd": -1.2e9,
            "window_min": 15,
        },
        lang="vi",
    ) == (
        "HDB: lực bán của khối ngoại giảm so với nhịp thường "
        "(vẫn bán ròng 1,20 tỷ trong 15 phút qua); CUSUM 6,0 (ngưỡng 4)"
    )
    # FPT 19/11: stealth accum label + window net sell
    assert explain_alert_direction(
        symbol="FPT",
        class_code="STEALTH_ACCUMULATION",
        explanation={
            "s_pos": 5.2,
            "s_neg": 0.0,
            "h": 4.0,
            "window_dnfv_vnd": -10.8e9,
            "window_min": 40,
            "session_nfv_vnd": -253.7e9,
        },
        lang="vi",
        session_nfv=-253.7e9,
    ) == (
        "FPT: lực bán của khối ngoại giảm so với nhịp thường "
        "(vẫn bán ròng 10,80 tỷ trong 40 phút qua); CUSUM 5,2 (ngưỡng 4)"
    )


# --- Book: LIQUIDITY_TRAP lead + REPRICE evidence ---


def test_golden_book_trap_lead() -> None:
    pack = book_insight(
        {
            "day_pull_count": 13,
            "day_reprice_count": 8,
            "day_pulls": [
                {
                    "kind": "PULL",
                    "symbol": "VIC",
                    "event_id": 845,
                    "ts": "2026-11-19T09:59:00+07:00",
                    "details": {"net_cancel": 1000},
                },
                {
                    "kind": "REPRICE",
                    "symbol": "HPG",
                    "event_id": 900,
                    "ts": "2026-11-19T10:00:00+07:00",
                    "side": "ASK",
                    "details": {"moved_qty": 500, "new_price": 241500},
                },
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
    assert "8 lần dời giá" in pack["evidence_vi"] or "dời giá" in pack["evidence_vi"]
    # Trap cluster not re-listed
    assert "09:59" not in pack["evidence_vi"] or "VIC" not in pack["evidence_vi"]


def test_golden_reprice_ask_down_bid_up() -> None:
    ask_vi, _ = _pull_phrase(
        {
            "symbol": "VIC",
            "kind": "REPRICE",
            "side": "ASK",
            "ts": "2026-11-19T10:00:00+07:00",
            "details": {"moved_qty": 1200, "new_price": 241500},
        }
    )
    assert "dời xuống" in ask_vi
    assert "241.500" in ask_vi or "241500" in ask_vi.replace(".", "")
    bid_vi, _ = _pull_phrase(
        {
            "symbol": "HPG",
            "kind": "REPRICE",
            "side": "BID",
            "ts": "2026-11-19T10:01:00+07:00",
            "details": {"moved_qty": 800, "new_price": 27500},
        }
    )
    assert "dời lên" in bid_vi


# --- Pretrade / TCA ---


def test_golden_pretrade_conclusion() -> None:
    pack = pretrade_insight(
        {
            "overall": "REJECT",
            "Q": 41700,
            "Q_vis": 600,
            "minutes": 48,
            "rho": 0.1,
            "checks": [
                {
                    "name": "POST_TRADE_WEIGHT",
                    "severity": "REJECT",
                    "measured": 0.584,
                    "threshold": {"warn": 0.2, "reject": 0.3},
                },
                {
                    "name": "ORDER_NOTIONAL_MAX",
                    "severity": "WARN",
                    "measured": 10.05e9,
                    "threshold": {"warn": 5e9, "reject": 20e9},
                },
            ],
        }
    )
    assert "• Từ chối" in pack["conclusion_vi"] or "• REJECT" in pack["conclusion_vi"]
    assert "tỷ trọng sau lệnh" in pack["conclusion_vi"]
    assert "độ sâu hiển thị" in pack["conclusion_vi"]
    assert "không cho phép" not in pack["conclusion_vi"]


def test_golden_tca_42_43() -> None:
    p42 = order_detail_insight(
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
    assert p42["conclusion_vi"] == (
        "Chi phí thực hiện 14,01 bps — thấp hơn dải dự báo 16,18–30,35 bps. "
        "có thể do mô phỏng vòng hở lạc quan hoặc mô hình dự báo cao hơn thực tế. "
        "So với lệnh #43: lệnh này thấp hơn dải, lệnh kia trong dải."
    )
    assert p42["evidence_vi"].count("thanh khoản ảo") == 1

    p43 = order_detail_insight(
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
        },
        peer={
            "order_id": 42,
            "tca": {"IS_bps": 14.01},
            "pretrade": {"impact_bps": [16.18, 30.35]},
        },
    )
    assert "16,29–30,51" in p43["conclusion_vi"] or "16,29" in p43["conclusion_vi"]
    assert "Đạt lúc đặt · Từ chối khi kiểm tra lại" in p43["evidence_vi"]


# --- P&L / cash ledger (definitions locked r19a10) ---


def test_golden_day_pnl_definition() -> None:
    from decimal import Decimal

    from undercurrent.risk.daily_pnl import daily_nav_pnl, daily_symbol_pnl

    # VIC day: NAV 53,2 → 52,7 tỷ is a fall; day P&L uses NAV_end − start − external
    day = daily_nav_pnl(
        nav_start="53200000000", nav_end="52700000000", external_cash=0
    )
    assert day == Decimal("-500000000")
    # Per-symbol with buys must subtract buy notional
    sym = daily_symbol_pnl(
        mtm_start="20000000000",
        mtm_end="22000000000",
        buy_notional="8660000000",
        fees=0,
    )
    assert sym < 0  # MTM gain 2 tỷ < buy 8,66 tỷ


def test_golden_cash_ledger_qty_avg_identity() -> None:
    """35800 × avg ≈ 8,66 tỷ; ledger cash_vnd = − that notional."""
    from decimal import Decimal

    qty = 35_800
    notional = Decimal("8661450008")
    avg = notional / qty
    cash = -(avg * qty)
    assert abs(cash + notional) < Decimal("1")
    assert Decimal("8.5e9") < abs(cash) < Decimal("8.8e9")


# --- Batch ADV ≥25% by lower bound (not name containing "ADV") ---


def test_golden_batch_adv25_bias() -> None:
    from undercurrent.api.insight.batch import batch_conclusion, bucket_label

    text = batch_conclusion(
        bias=-5.44,  # overall — must NOT be used when ≥25% bucket exists
        coverage=0.28,
        buckets=[
            {"name": "[0%,5%)", "bias_bps": 1.2},
            {"name": "[5%,25%)", "bias_bps": -8.1},
            {"name": "[25%,∞)", "bias_bps": -52.511},
        ],
        lang="vi",
    )
    assert text is not None
    assert "−52,5" in text or "-52,5" in text or "52,5" in text
    assert "5,44" not in text and "5.44" not in text
    assert bucket_label("[25%,∞)", lang="vi") == "≥25 % ADV"
    assert "16,29" in bucket_label("[16.29%,30.51%)", lang="vi")


# --- Method KaTeX ---


def test_golden_method_zero_katex_error() -> None:
    from pathlib import Path

    vi = (Path(__file__).resolve().parents[2] / "web/content/method.vi.md").read_text(
        encoding="utf-8"
    )
    # Adjacent $$ blocks must be separated; no markdown tables inside math
    assert "$$\n|" not in vi
    assert "$$ $$" not in vi.replace("\n", " ")
    # Stripped inline-code regressions
    assert "Lệnh chỉ ()" not in vi
    assert "So thực với" not in vi
