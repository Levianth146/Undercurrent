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
            "s_neg": 0.2,
            "warmup": False,
            "open_alerts": [{"alert_type": "STEALTH_ACCUMULATION"}],
        },
        {"symbol": "VNM", "class": "NEUTRAL", "abs_z": 0.5, "s_pos": 0.1, "s_neg": 0.1},
    ]
    out = foreign_quick_read(ranking, quality="OK")
    assert "VIC" in out["vi"] and "VIC" in out["en"]
    assert "3.25" in out["vi"]
    assert "tích lũy" in out["vi"].lower() or "Đỉnh tích" in out["vi"]
    assert "accumulation" in out["en"].lower()
    assert "1" in out["vi"]  # open alert count
    assert "Lưu ý" not in out["vi"]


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
    assert "warmup" in out["vi"].lower() or "Warmup" in out["en"] or "warmup" in out["en"]
    assert "STALE" in out["vi"] or "STALE" in out["en"]
    assert "phân phối" in out["vi"].lower() or "distribution" in out["en"].lower()


def test_foreign_empty() -> None:
    out = foreign_quick_read([], quality="NO_DATA")
    assert "Không có" in out["vi"]
    assert "No foreign" in out["en"]


def test_book_pulls_and_stale_share() -> None:
    payload = {
        "ranking": [{"symbol": "A"}, {"symbol": "B"}],
        "STALE_BOOK_totals": 1,
        "events": [
            {
                "kind": "PULL",
                "symbol": "VIC",
                "ts": "2026-11-19T10:31:00+07:00",
                "price": 50000,
                "qty": 1000,
                "details": {"wall_qty_t0": 2000, "net_cancel": 800, "qty_vnd": 40_000_000},
            },
            {"kind": "WALL", "symbol": "VNM", "ts": "2026-11-19T10:32:00+07:00"},
        ],
    }
    out = book_quick_read(payload, quality="OK")
    assert "PULL" in out["vi"] and "PULL" in out["en"]
    assert "VIC" in out["vi"]
    assert "STALE_BOOK" in out["vi"]
    assert "50.0%" in out["vi"] or "50.0" in out["vi"]


def test_book_no_pulls_degraded() -> None:
    payload = {"ranking": [{"symbol": "X"}], "STALE_BOOK_totals": 0, "events": []}
    out = book_quick_read(payload, quality="DEGRADED", dq_flags=["DEGRADED"])
    assert "Không có PULL" in out["vi"]
    assert "DEGRADED" in out["vi"] or "DEGRADED" in out["en"]


def test_pretrade_visible_share_and_warnings() -> None:
    result = {
        "pct_vis": 0.35,
        "minutes": 12,
        "overall": "WARN",
        "checks": [
            {"code": "ADV_SHARE", "severity": "WARN"},
            {"code": "OK_CHECK", "severity": "INFO"},
            {"id": "LIMIT", "status": "REJECT"},
        ],
    }
    out = pretrade_quick_read(result)
    assert "35.0%" in out["vi"]
    assert "12" in out["vi"] and "phút" in out["vi"]
    assert "cảnh báo" in out["vi"].lower()
    assert "ADV_SHARE" in out["vi"] and "LIMIT" in out["vi"]
    assert "35.0%" in out["en"]
    assert "WARN" in out["en"] or "gate" in out["en"].lower()


def test_order_detail_inside_band() -> None:
    tca = {"IS_bps": 8.5, "open_loop_bias_note": "Open-loop bias applies."}
    pre = {"impact_bps": [5.0, 12.0]}
    out = order_detail_quick_read(tca, pre)
    assert "8.50" in out["vi"]
    assert "trong" in out["vi"]
    assert "inside" in out["en"]
    assert "Open-loop" in out["vi"] and "Open-loop" in out["en"]


def test_order_detail_no_tca() -> None:
    out = order_detail_quick_read({}, {})
    assert "Chưa có TCA" in out["vi"]
    assert "No realized TCA" in out["en"]
