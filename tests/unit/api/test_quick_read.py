"""Unit tests for insight-layer Đọc nhanh / quick_read (no ⟨⟩ glyphs)."""

from __future__ import annotations

from undercurrent.api.quick_read import (
    book_quick_read,
    foreign_quick_read,
    order_detail_quick_read,
    pretrade_quick_read,
)


def _assert_structured(out: dict[str, str]) -> None:
    for key in (
        "conclusion_vi",
        "conclusion_en",
        "evidence_vi",
        "evidence_en",
        "caveat_vi",
        "caveat_en",
        "vi",
        "en",
    ):
        assert key in out
    assert "⟨" not in out["vi"] and "⟩" not in out["vi"]
    assert "⟨" not in out["en"] and "⟩" not in out["en"]


def test_foreign_accumulation_template() -> None:
    ranking = [
        {
            "symbol": "VIC",
            "class": "STEALTH_ACCUMULATION",
            "abs_z": 3.25,
            "s_pos": 4.1,
            "s_neg": 0.0,
            "warmup": False,
            "open_alerts": [{"alert_type": "STEALTH_ACCUMULATION"}],
        },
        {"symbol": "VNM", "class": "NEUTRAL", "abs_z": 0.5, "s_pos": 0.1, "s_neg": 0.1},
    ]
    out = foreign_quick_read(ranking, quality="OK")
    _assert_structured(out)
    assert "VIC" in out["conclusion_vi"]
    assert "VIC" in out["evidence_vi"]
    assert "Tích lũy âm thầm" in out["evidence_vi"]
    assert "stealth accumulation" in out["evidence_en"]
    assert "STEALTH_ACCUMULATION" not in out["vi"]
    assert "**VIC**" in out["evidence_vi"]
    assert "VIC" in out["conclusion_vi"] and "VIC" in out["evidence_vi"]
    assert out["vi"] == f'{out["conclusion_vi"]} {out["evidence_vi"]}'.strip()


def test_foreign_conclusion_subset_of_ranking() -> None:
    """conclusion ⊆ evidence ⊆ table — never name unclassed ranks 12–13."""
    ranking = [
        {
            "symbol": "MSN",
            "class": "STEALTH_ACCUMULATION",
            "s_pos": 12.0,
            "s_neg": 0.0,
            "abs_z": 5.0,
        },
        {"symbol": "VCB", "class": "—", "s_pos": 0.0, "s_neg": 0.0, "abs_z": 0.1},
        {"symbol": "BSR", "class": None, "s_pos": 0.0, "s_neg": 0.0, "abs_z": 0.1},
    ]
    out = foreign_quick_read(ranking)
    assert "MSN" in out["conclusion_vi"]
    assert "VCB" not in out["conclusion_vi"]
    assert "BSR" not in out["conclusion_vi"]
    assert "MSN" in out["evidence_vi"]


def test_foreign_warmup_caveat() -> None:
    ranking = [
        {
            "symbol": "HPG",
            "class": "STEALTH_DISTRIBUTION",
            "abs_z": 2.0,
            "s_pos": 0.1,
            "s_neg": 3.0,
            "warmup": True,
            "open_alerts": [],
        }
    ]
    out = foreign_quick_read(ranking, quality="STALE", dq_flags=["STALE"])
    assert (
        "khởi động" in out["caveat_vi"].lower()
        or "warming" in out["caveat_en"].lower()
    )
    assert "cũ" in out["caveat_vi"] or "stale" in out["caveat_en"].lower()
    assert "Phân phối âm thầm" in out["evidence_vi"]
    assert "STEALTH_DISTRIBUTION" not in out["vi"]


def test_foreign_empty() -> None:
    out = foreign_quick_read([], quality="NO_DATA")
    _assert_structured(out)
    assert "Không có" in out["conclusion_vi"]
    assert "No foreign" in out["conclusion_en"] or "No classed" in out["conclusion_en"]


def test_book_day_pulls_and_stale() -> None:
    payload = {
        "at": "10:30",
        "whole_day": False,
        "STALE_BOOK_totals": 257,
        "day_pull_count": 3,
        "day_reprice_count": 2,
        "full_session_pull_count": 3,
        "day_pulls": [
            {
                "kind": "PULL",
                "symbol": "VIC",
                "ts": "2026-11-19T10:05:00+07:00",
                "price": 50000,
                "details": {"net_cancel": 18600},
            },
            {
                "kind": "PULL",
                "symbol": "FPT",
                "ts": "2026-11-19T09:17:00+07:00",
                "details": {"net_cancel": 1000},
            },
            {
                "kind": "PULL",
                "symbol": "SSI",
                "ts": "2026-11-19T10:20:00+07:00",
                "details": {"net_cancel": 500},
            },
        ],
        "alerts": [],
    }
    out = book_quick_read(payload, quality="OK")
    _assert_structured(out)
    assert "Đến 10:30:" in out["conclusion_vi"]
    assert "3 lần rút" in out["conclusion_vi"]
    assert "2 lần dời giá" in out["conclusion_vi"] or "dời giá" in out["evidence_vi"]
    assert "**VIC**" in out["evidence_vi"] and "10:05" in out["evidence_vi"]
    assert "Đã lọc" in out["evidence_vi"]
    assert "khung dữ liệu gửi lại trạng thái cũ" in out["evidence_vi"]
    assert (
        "257" in out["evidence_vi"]
        or "261" in out["evidence_vi"]
        or "filtered" in out["evidence_en"].lower()
    )
    assert "large order pulls" in out["conclusion_en"].lower()


def test_book_liquidity_trap_leads() -> None:
    payload = {
        "day_pull_count": 3,
        "day_pulls": [
            {
                "kind": "PULL",
                "symbol": "VIC",
                "ts": "2026-11-19T09:59:00+07:00",
                "details": {"net_cancel": 1000},
            }
        ],
        "alerts": [
            {
                "alert_type": "LIQUIDITY_TRAP",
                "symbol": "VIC",
                "started_at": "2026-11-19T09:59:00+07:00",
                "explanation": {"n_pulls": 3, "side": "ASK"},
            }
        ],
    }
    out = book_quick_read(payload)
    assert "Bẫy thanh khoản" in out["conclusion_vi"]
    assert "VIC" in out["conclusion_vi"]
    assert "09:59" in out["conclusion_vi"]
    assert "3" in out["conclusion_vi"]


def test_book_pull_count_excludes_reprice() -> None:
    payload = {
        "day_pull_count": 2,
        "day_reprice_count": 3,
        "day_pulls": [
            {
                "kind": "PULL",
                "symbol": "VIC",
                "ts": "2026-11-19T09:58:00+07:00",
                "details": {"net_cancel": 1000},
            },
            {
                "kind": "PULL",
                "symbol": "VIC",
                "ts": "2026-11-19T09:58:30+07:00",
                "details": {"net_cancel": 2000},
            },
            {
                "kind": "REPRICE",
                "symbol": "FPT",
                "ts": "2026-11-19T10:00:00+07:00",
                "details": {"moved_qty": 500},
            },
        ],
        "alerts": [],
    }
    out = book_quick_read(payload, quality="OK")
    assert "2 lần rút" in out["conclusion_vi"]
    assert "3 lần dời giá" in out["conclusion_vi"]
    assert "VIC" in out["evidence_vi"] and "09:58" in out["evidence_vi"]
    assert "2 lần" in out["evidence_vi"]


def test_book_no_pulls_degraded() -> None:
    payload = {
        "day_pulls": [],
        "day_pull_count": 0,
        "STALE_BOOK_totals": 0,
        "alerts": [],
    }
    out = book_quick_read(payload, quality="DEGRADED", dq_flags=["DEGRADED"])
    assert "Không có rút" in out["conclusion_vi"] or "rút lệnh" in out["conclusion_vi"]
    assert "suy giảm" in out["caveat_vi"] or "degraded" in out["caveat_en"]


def test_pretrade_reject_leads_with_depth_mult() -> None:
    result = {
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
                "threshold": 0.30,
            },
            {
                "name": "ORDER_NOTIONAL_MAX",
                "severity": "WARN",
                "measured": 10e9,
                "threshold": {"warn": 5e9, "reject": 20e9},
            },
            {
                "name": "POST_TRADE_HHI",
                "severity": "WARN",
                "measured": 0.4,
                "threshold": {"warn": 0.25, "reject": 0.35},
            },
        ],
    }
    out = pretrade_quick_read(result)
    _assert_structured(out)
    assert "Từ chối" in out["conclusion_vi"]
    assert "tỷ trọng" in out["conclusion_vi"]
    assert "58,3%" in out["conclusion_vi"] or "58.3%" in out["conclusion_vi"]
    assert "× độ sâu" in out["conclusion_vi"]
    assert "ngưỡng cảnh báo" in out["conclusion_vi"]
    assert "trần từ chối" in out["conclusion_vi"]
    assert "HHI" not in out["conclusion_vi"]
    assert "không cho phép" not in out["conclusion_vi"]
    assert "1,5%" not in out["conclusion_vi"]


def test_pretrade_visible_depth_human_sentence() -> None:
    # When depth mult is available, prefer numeric ×depth over soft "không đáng tin"
    result = {
        "Q": 1000,
        "Q_vis": 500,
        "minutes": 5,
        "overall": "WARN",
        "checks": [
            {
                "name": "DATA_QUALITY",
                "severity": "WARN",
                "measured": ["VISIBLE_DEPTH_UNRELIABLE"],
                "threshold": "none allowed",
            }
        ],
    }
    out = pretrade_quick_read(result)
    assert "VISIBLE_DEPTH_UNRELIABLE" not in out["conclusion_vi"]
    assert "× độ sâu" in out["conclusion_vi"] or "độ sâu" in out["conclusion_vi"]


def test_order_detail_inside_band() -> None:
    tca = {
        "IS_bps": 8.5,
        "open_loop_bias_note": "Open-loop bias applies.",
        "filled_qty": 5000,
        "target_qty": 5000,
        "duration_min": 4,
        "fee_vnd": 120_000,
    }
    pre = {"impact_bps": [5.0, 12.0]}
    out = order_detail_quick_read(tca, pre)
    _assert_structured(out)
    assert "8,50" in out["conclusion_vi"]
    assert "trong" in out["conclusion_vi"]
    assert "5,00–12,00" in out["conclusion_vi"]
    assert "inside" in out["conclusion_en"]
    assert "Khớp" in out["evidence_vi"]
    assert "5.000/5.000" in out["evidence_vi"]
    assert "open-loop" in out["caveat_vi"].lower() or "vòng hở" in out["caveat_vi"]


def test_order_detail_refused_and_peer() -> None:
    tca = {
        "IS_bps": 14.01,
        "open_loop_bias_note": "Open-loop bias applies.",
        "filled_qty": 40300,
        "phantom_refused_qty": 13800,
        "duration_min": 59,
        "fee_vnd": 15_000_000,
    }
    pre = {"impact_bps": [16.18, 30.35]}
    peer = {
        "order_id": 43,
        "tca": {"IS_bps": 20.0, "forecast_impact_bps": [16.0, 30.0]},
        "pretrade": {"impact_bps": [16.0, 30.0]},
    }
    out = order_detail_quick_read(
        tca,
        pre,
        order={"qty": 40300, "order_id": 42, "gate_overall": "PASS"},
        fills=[
            {"ts": "2026-11-16T09:00:00+07:00", "fee_vnd": 7_500_000},
            {"ts": "2026-11-16T09:59:00+07:00", "fee_vnd": 7_500_000},
        ],
        peer=peer,
    )
    assert "14,01" in out["conclusion_vi"]
    assert "thấp hơn" in out["conclusion_vi"]
    assert "lệnh #43" in out["conclusion_vi"] or "#43" in out["conclusion_vi"]
    assert "13.800" in out["evidence_vi"]
    assert "thanh khoản ảo" in out["evidence_vi"]
    assert "biến mất" in out["evidence_vi"]
    assert "không phải phần chưa khớp" in out["evidence_vi"]
    assert out["evidence_vi"].count("thanh khoản ảo") == 1


def test_order_detail_gate_recheck() -> None:
    out = order_detail_quick_read(
        {"IS_bps": 20.0, "filled_qty": 1000, "target_qty": 1000},
        {"impact_bps": [16.0, 30.0], "overall": "REJECT"},
        order={
            "order_id": 43,
            "gate_overall": "PASS",
            "gate_recheck": "REJECT",
            "qty": 1000,
        },
    )
    assert "Đạt lúc đặt" in out["evidence_vi"]
    assert "Từ chối khi kiểm tra lại" in out["evidence_vi"]


def test_order_detail_no_tca() -> None:
    out = order_detail_quick_read({}, {})
    _assert_structured(out)
    assert "Chưa có chi phí thực hiện" in out["conclusion_vi"]
    assert "No realized TCA" in out["conclusion_en"]


def test_order_detail_cancelled_not_applicable() -> None:
    out = order_detail_quick_read({}, {}, order={"status": "CANCELLED"})
    _assert_structured(out)
    assert out["conclusion_vi"] == "Không áp dụng (lệnh đã hủy)."
    assert out["conclusion_en"] == "Not applicable (order cancelled)."
