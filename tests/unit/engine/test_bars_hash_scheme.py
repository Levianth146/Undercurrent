"""bars_hash scheme 2: reused (DB round-trip) and fresh bars hash identically.

Regression for 2026-11-26: the reuse path hashed Decimal('20500.00') / UTC datetimes while
the fresh path hashed 20500.0 / builder datetimes → same content, different bars_hash
(19/11: 878f9b7c reuse vs 8460b175 fresh).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from undercurrent.bars.builder import BarRow
from undercurrent.engine import main as em
from undercurrent.engine.run_id import HASH_SCHEME, bars_hash

ICT = timezone(timedelta(hours=7))
CFG = "cfg-test"


def _fresh_row(**over: object) -> BarRow:
    base: dict[str, object] = {
        "symbol": "HPG",
        "bar_sec": 60,
        "bar_end": datetime(2026, 11, 19, 9, 16, tzinfo=ICT),
        "session_date": date(2026, 11, 19),
        "slot": 1,
        "last_px": 20500.0,
        "mid_px": 20475.0,
        "vol": 42500,
        "val": 870325000.004,  # NUMERIC(22,2) stores 870325000.00
        "f_buy_val": 0.0,
        "f_sell_val": None,
        "spread_ticks_twa": 1.0,
        "depth_bid_vnd_twa": 4810402414.290042,
        "depth_ask_vnd_twa": 2265660165.6816344,
        "obi_twa": 0.36617738502937197,
        "wobi_twa": 0.37330437825929463,
        "ofi": -100,
        "cancel_bid": 7100,
        "cancel_ask": 400,
        "exec_bid": 19200,
        "exec_ask": 23300,
        "open_interest": None,
        "n_snapshots": 46,
        "quality_flags": ["FEED_GAP"],
    }
    base.update(over)
    return BarRow(**base)  # type: ignore[arg-type]


def _db_dict(row: BarRow) -> dict[str, object]:
    """Shape returned by load_bars_for_config (psycopg types for analytics.bar)."""
    d = em._bar_row_dict(row, config_hash_s=CFG)

    def num2(v: object) -> Decimal | None:
        return None if v is None else Decimal(repr(v)).quantize(Decimal("0.01"))

    for k in ("last_px", "mid_px", "val", "f_buy_val", "f_sell_val"):
        d[k] = num2(d[k])
    d["bar_end"] = row.bar_end.astimezone(UTC)
    return d


def test_hash_scheme_is_2() -> None:
    assert HASH_SCHEME == 2


def test_bars_hash_reused_equals_fresh() -> None:
    fresh = [
        _fresh_row(),
        _fresh_row(symbol="FPT", bar_end=datetime(2026, 11, 19, 9, 17, tzinfo=ICT)),
    ]
    fresh_dicts = [em._bar_row_dict(r, config_hash_s=CFG) for r in fresh]
    reused_dicts = [_db_dict(r) for r in fresh]
    assert bars_hash(fresh_dicts) == bars_hash(reused_dicts)


def test_engine_reuse_roundtrip_hash_equal() -> None:
    """DB dicts → BarRow (engine reuse path) → hash equals the fresh hash."""
    fresh = [_fresh_row()]
    via_reuse = em._dicts_to_bar_rows([_db_dict(r) for r in fresh])
    assert bars_hash([em._bar_row_dict(r, config_hash_s=CFG) for r in via_reuse]) == bars_hash(
        [em._bar_row_dict(r, config_hash_s=CFG) for r in fresh]
    )


def test_bars_hash_order_and_tz_independent() -> None:
    a = em._bar_row_dict(_fresh_row(), config_hash_s=CFG)
    b = em._bar_row_dict(
        _fresh_row(symbol="AAA", bar_end=datetime(2026, 11, 19, 2, 17, tzinfo=UTC)),
        config_hash_s=CFG,
    )
    assert bars_hash([a, b]) == bars_hash([b, a])


def test_bars_hash_detects_content_change() -> None:
    a = em._bar_row_dict(_fresh_row(), config_hash_s=CFG)
    b = em._bar_row_dict(_fresh_row(vol=42600), config_hash_s=CFG)
    c = em._bar_row_dict(_fresh_row(obi_twa=0.3661773850293721), config_hash_s=CFG)
    assert bars_hash([a]) != bars_hash([b])
    assert bars_hash([a]) != bars_hash([c])  # DOUBLE columns keep full precision


def test_bars_hash_ignores_run_scoped_keys() -> None:
    a = em._bar_row_dict(_fresh_row(), config_hash_s=CFG)
    b = dict(a, run_id="R-1", created_at=datetime(2026, 1, 1, tzinfo=UTC))
    assert bars_hash([a]) == bars_hash([b])


def test_a_only_with_reused_bars_still_streams_for_room() -> None:
    """FORMULAS §A room_tight needs room_asof from the NEO stream; A-only must stream."""
    assert em._need_stream(build_bars=False, want_a=True, want_b=False, want_sim=False)
    assert not em._need_stream(build_bars=False, want_a=False, want_b=False, want_sim=False)
    assert em._need_stream(build_bars=True, want_a=False, want_b=False, want_sim=False)


def _prior(**output: str) -> dict:
    base = {"bronze_neo_fp": "fp", "config_hash": CFG, "bars_logic": "bars-v2"}
    return {"status": "ok", "output_hashes": {**base, **output}}


def test_bars_are_reused_only_from_the_same_bars_logic(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stored bars built by another bars version must be rebuilt, never reused."""
    monkeypatch.setitem(em.MODULE_LOGIC_VERSION, "bars", "bars-v2")

    def ok(prior: dict | None, *, omit: bool = False) -> bool:
        return em._can_reuse_bars(prior, bronze_fp="fp", cfg=CFG, omit_bars=omit)

    assert ok(_prior())
    assert not ok(_prior(bars_logic="bars-v1"))
    assert not ok(_prior(bars_logic="bars-v1"), omit=True)
    legacy = _prior()
    del legacy["output_hashes"]["bars_logic"]  # rows written before the key existed
    assert not ok(legacy)
    assert not ok(legacy, omit=True)
    # unchanged rules for the same logic
    assert ok(_prior(bronze_neo_fp="other"), omit=True)
    assert not ok(_prior(bronze_neo_fp="other"))
    assert not ok(None)
