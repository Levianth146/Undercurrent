"""Unit tests for deterministic Đọc nhanh / quick_read templates."""

from __future__ import annotations

from undercurrent.api.quick_read import (
    book_quick_read,
    foreign_quick_read,
    order_detail_quick_read,
    pretrade_quick_read,
)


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
    assert "VIC" in out["vi"] and "VIC" in out["en"]
    assert "⟨3.25⟩" in out["vi"]
    assert "Tích lũy âm thầm" in out["vi"]
    assert "stealth accumulation" in out["en"]
    assert "STEALTH_ACCUMULATION" not in out["vi"]
    assert "S−=0.00" not in out["vi"]
    assert "bán ròng không đáng kể" in out["vi"]
    assert "negligible net selling" in out["en"]
    assert out.get("caveat_vi") == ""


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
    assert "Phân phối âm thầm" in out["vi"]
    assert "STEALTH_DISTRIBUTION" not in out["vi"]


def test_foreign_empty() -> None:
    out = foreign_quick_read([], quality="NO_DATA")
    assert "Không có" in out["vi"]
    assert "No foreign" in out["en"]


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
    assert out["vi"].startswith("Trong phiên:")
    assert "⟨3⟩ PULL" in out["vi"] or "3⟩ PULL" in out["vi"]
    assert "VIC" in out["vi"] and "14:28" in out["vi"]
    assert "STALE_BOOK" in out["vi"] and "257" in out["vi"]
    assert "86.7" in out["vi"]  # 26/30
    assert "Slot" in out["vi"] and "10:30" in out["vi"]
    assert out["en"].startswith("Session:")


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
    assert "không có PULL" in out["vi"]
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
    assert "⟨35.0⟩" in out["vi"] or "35.0" in out["vi"]
    assert "12" in out["vi"] and "phút" in out["vi"]
    assert "Cảnh báo" in out["caveat_vi"]
    assert "ADV SHARE" in out["caveat_vi"] or "ADV_SHARE" in out["caveat_vi"].replace(" ", "_")


def test_order_detail_inside_band() -> None:
    tca = {"IS_bps": 8.5, "open_loop_bias_note": "Open-loop bias applies."}
    pre = {"impact_bps": [5.0, 12.0]}
    out = order_detail_quick_read(tca, pre)
    assert "8.50" in out["vi"]
    assert "trong" in out["vi"]
    assert "inside" in out["en"]
    assert "open-loop" in out["caveat_vi"].lower()
    assert "tác động vĩnh viễn" in out["caveat_vi"]
    assert "Open-loop" in out["caveat_en"]
    assert "permanent impact" in out["caveat_en"]
    # vi caveat must not carry raw English TCA note
    assert "square-root forecast" not in out["caveat_vi"]


def test_order_detail_no_tca() -> None:
    out = order_detail_quick_read({}, {})
    assert "Chưa có TCA" in out["vi"]
    assert "No realized TCA" in out["en"]
