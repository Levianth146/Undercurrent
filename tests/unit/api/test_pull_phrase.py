"""Book quick-read pull phrase: GMT+7 clock + pulled_net × price (not wall)."""

from __future__ import annotations

from datetime import UTC, datetime

from undercurrent.api.quick_read import _clock_hhmm, _pull_phrase, _pull_qty, _vnd, book_quick_read


def test_clock_hhmm_converts_utc_datetime_to_hcm() -> None:
    # 07:28 UTC → 14:28 +07
    dt = datetime(2026, 11, 20, 7, 28, 8, tzinfo=UTC)
    assert _clock_hhmm(dt) == "14:28"
    assert _clock_hhmm("2026-11-20T07:28:08+00:00") == "14:28"
    assert _clock_hhmm("2026-11-20 07:18:00+00:00") == "14:18"  # str(datetime) form
    assert _clock_hhmm("2026-11-20T03:28:00Z") == "10:28"


def test_pull_qty_prefers_net_cancel_not_wall() -> None:
    e = {
        "qty": 22900,
        "price": 240700,
        "details": {"net_cancel": 18600, "wall_qty_t0": 22900, "qty_vnd": 5_512_030_000},
    }
    assert _pull_qty(e) == 18600
    assert abs(_vnd(e) - 18600 * 240700) < 1


def test_pull_phrase_vic_gas_billions() -> None:
    """User fixtures: VIC 18.600×240.700≈4,48 tỷ; VIC 8.800×240.400≈2,12; GAS 11.000×69.800≈0,77."""
    cases = [
        (
            {
                "symbol": "VIC",
                "ts": "2026-11-20T07:28:08+00:00",
                "price": 240700,
                "qty": 22900,
                "details": {"net_cancel": 18600, "wall_qty_t0": 22900, "qty_vnd": 5_512_030_000},
            },
            "14:28",
            "18.600",
            "4,48",
        ),
        (
            {
                "symbol": "VIC",
                "ts": datetime(2026, 11, 20, 7, 18, 0, tzinfo=UTC),
                "price": 240400,
                "qty": 12000,
                "details": {"net_cancel": 8800, "wall_qty_t0": 12000},
            },
            "14:18",
            "8.800",
            "2,12",
        ),
        (
            {
                "symbol": "GAS",
                "ts": "2026-11-20T03:28:00Z",
                "price": 69800,
                "qty": 15000,
                "details": {"pulled_net": 11000, "wall_qty_t0": 15000},
            },
            "10:28",
            "11.000",
            "0,77",
        ),
    ]
    for e, hhmm, qty_disp, bn in cases:
        vi, en = _pull_phrase(e)
        assert hhmm in vi and hhmm in en
        assert qty_disp in vi
        assert bn in vi
        assert "wall" not in vi.lower()


def test_book_quick_read_ranks_by_pulled_vnd() -> None:
    payload = {
        "at": "14:30",
        "STALE_BOOK_totals": 10,
        "STALE_BOOK_symbols": 3,
        "universe_n": 30,
        "day_pull_count": 2,
        "whole_day": True,
        "day_pulls": [
            {
                "kind": "PULL",
                "symbol": "VIC",
                "ts": "2026-11-20T07:28:08+00:00",
                "price": 240700,
                "qty": 22900,
                "details": {"net_cancel": 18600, "wall_qty_t0": 22900, "qty_vnd": 5_512_030_000},
            },
            {
                "kind": "PULL",
                "symbol": "GAS",
                "ts": "2026-11-20T03:28:00Z",
                "price": 69800,
                "qty": 15000,
                "details": {"net_cancel": 11000, "wall_qty_t0": 15000},
            },
        ],
        "events": [],
    }
    out = book_quick_read(payload, quality="OK")
    # VIC first (larger pulled VND); GMT+7 clocks
    assert out["evidence_vi"].index("**VIC**") < out["evidence_vi"].index("**GAS**")
    assert "14:28" in out["evidence_vi"]
    assert "10:28" in out["evidence_vi"]
    assert "4,48" in out["evidence_vi"]
    assert "0,77" in out["evidence_vi"]
