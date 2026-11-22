"""Unit tests for deterministic Đọc nhanh / quick_read templates."""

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
    assert "VIC" in out["conclusion_vi"] or "VIC" in out["evidence_vi"]
    assert "VIC" in out["conclusion_en"] or "VIC" in out["evidence_en"]
    assert "⟨3.25⟩" in out["evidence_vi"]
    assert "Tích lũy âm thầm" in out["evidence_vi"]
    assert "stealth accumulation" in out["evidence_en"]
    assert "STEALTH_ACCUMULATION" not in out["vi"]
    assert "S−=0.00" not in out["vi"]
    assert "S− 0.00" not in out["vi"]
    assert "bán ròng không đáng kể" in out["evidence_vi"]
    assert "negligible net selling" in out["evidence_en"]
    assert "**VIC**" in out["evidence_vi"]
    assert out.get("caveat_vi") == ""
    assert out["vi"] == f'{out["conclusion_vi"]} {out["evidence_vi"]}'.strip()
    assert "Lưu ý:" not in out.get("caveat_vi", "")
    assert "Note:" not in out.get("caveat_en", "")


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
    assert "warmup" in out["caveat_vi"].lower() or "warmup" in out["caveat_en"].lower()
    assert "STALE" in out["caveat_vi"] or "STALE" in out["caveat_en"]
    assert "Phân phối âm thầm" in out["evidence_vi"]
    assert "STEALTH_DISTRIBUTION" not in out["vi"]
    assert not out["caveat_vi"].startswith("Lưu ý:")
    assert not out["caveat_en"].startswith("Note:")


def test_foreign_empty() -> None:
    out = foreign_quick_read([], quality="NO_DATA")
    _assert_structured(out)
    assert "Không có" in out["conclusion_vi"]
    assert "No foreign" in out["conclusion_en"]
    assert out["evidence_vi"] == ""


def test_book_day_then_slot() -> None:
    payload = {
        "at": "10:30",
        "whole_day": False,
        "ranking": [{"symbol": "A"}, {"symbol": "B"}],
        "STALE_BOOK_totals": 257,
        "STALE_BOOK_symbols": 26,
        "universe_n": 30,
        "day_pull_count": 3,
        "day_pulls": [
            {
                "kind": "PULL",
                "symbol": "VIC",
                "ts": "2026-11-19T14:28:00+07:00",
                "price": 50000,
                "qty": 18600,
                "details": {"wall_qty_t0": 18600, "net_cancel": 18600, "qty_vnd": 4_500_000_000},
            },
            {
                "kind": "PULL",
                "symbol": "FPT",
                "ts": "2026-11-19T09:17:00+07:00",
                "details": {"net_cancel": 1000, "qty_vnd": 50_000_000},
            },
        ],
        "events": [
            {
                "kind": "PULL",
                "symbol": "VNM",
                "ts": "2026-11-19T10:31:00+07:00",
                "details": {"net_cancel": 500, "qty_vnd": 10_000_000},
            }
        ],
    }
    out = book_quick_read(payload, quality="OK")
    _assert_structured(out)
    assert "⟨3⟩" in out["conclusion_vi"]
    assert "**VIC**" in out["evidence_vi"] and "14:28" in out["evidence_vi"]
    assert "STALE_BOOK" in out["evidence_vi"] and "257" in out["evidence_vi"]
    assert "86.7" in out["evidence_vi"]
    assert "Slot" in out["evidence_vi"] and "10:30" in out["evidence_vi"]
    assert "large order pulls" in out["conclusion_en"].lower()


def test_book_no_pulls_degraded() -> None:
    payload = {
        "at": "10:30",
        "ranking": [{"symbol": "X"}],
        "STALE_BOOK_totals": 0,
        "STALE_BOOK_symbols": 0,
        "universe_n": 30,
        "day_pulls": [],
        "day_pull_count": 0,
        "events": [],
    }
    out = book_quick_read(payload, quality="DEGRADED", dq_flags=["DEGRADED"])
    assert "Không có rút" in out["conclusion_vi"] or "rút lệnh" in out["conclusion_vi"]
    assert "DEGRADED" in out["caveat_vi"] or "DEGRADED" in out["caveat_en"]


def test_pretrade_visible_share_and_warnings() -> None:
    result = {
        "pct_vis": 0.35,
        "minutes": 12,
        "overall": "WARN",
        "checks": [
            {"name": "ADV_SHARE", "severity": "WARN"},
            {"code": "OK_CHECK", "severity": "INFO"},
            {"id": "LIMIT", "status": "REJECT"},
        ],
    }
    out = pretrade_quick_read(result)
    _assert_structured(out)
    assert "⟨35,0⟩" in out["conclusion_vi"] or "⟨35.0⟩" in out["conclusion_vi"]
    assert "12" in out["evidence_vi"] and "phút" in out["evidence_vi"]
    assert "Cảnh báo" not in out["caveat_vi"]
    assert "Warnings" not in out["caveat_en"]
    assert "tỷ trọng ADV" in out["caveat_vi"]
    assert "ADV share" in out["caveat_en"]
    assert "ADV_SHARE" not in out["caveat_vi"]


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
    assert "open-loop" in out["caveat_vi"].lower()
    assert "tác động vĩnh viễn" in out["caveat_vi"]
    assert "square-root forecast" not in out["caveat_vi"]


def test_order_detail_below_band_with_fills() -> None:
    tca = {
        "IS_bps": 14.010022593099626,
        "open_loop_bias_note": "Open-loop bias applies.",
        "filled_qty": 40300,
        "phantom_refused_qty": 19800,
    }
    pre = {"impact_bps": [16.18, 30.35]}
    fills = [
        {"ts": "2026-11-16T09:00:00+07:00", "fee_vnd": 7_500_000},
        {"ts": "2026-11-16T09:59:00+07:00", "fee_vnd": 7_500_000},
    ]
    out = order_detail_quick_read(
        tca, pre, order={"qty": 40300}, fills=fills
    )
    assert "14,01" in out["conclusion_vi"]
    assert "thấp hơn" in out["conclusion_vi"]
    assert "16,18–30,35" in out["conclusion_vi"]
    assert "(" not in out["conclusion_vi"]
    assert "40.300/40.300" in out["evidence_vi"]
    assert "59" in out["evidence_vi"] and "phút" in out["evidence_vi"]
    assert "15,0 tr" in out["evidence_vi"]
    assert "19.800" in out["evidence_vi"]
    assert "32,9" in out["evidence_vi"]
    assert "open-loop" in out["caveat_vi"].lower()


def test_order_detail_no_tca() -> None:
    out = order_detail_quick_read({}, {})
    _assert_structured(out)
    assert "Chưa có TCA" in out["conclusion_vi"]
    assert "No realized TCA" in out["conclusion_en"]
    assert out["evidence_vi"] == ""