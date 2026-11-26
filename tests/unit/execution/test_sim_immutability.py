"""Sim results of finished orders are immutable unless MODULE_LOGIC["sim"] is bumped.

Regression for 2026-11-26: REPLAY of 16/11 silently rewrote order 42's TCA
(forecast band moved into the payload by 0275973 without a sim logic bump).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from undercurrent.execution.sim_immutability import (
    SimResultView,
    canon_fills,
    decide,
    result_key,
)

ICT = timezone(timedelta(hours=7))
T = datetime(2026, 11, 16, 13, 4, 38, 517657, tzinfo=ICT)
KEY = result_key(
    sim_logic="sim-execution-v2",
    config_hash="cfg1",
    pretrade_result_hash="pre1",
    bronze_neo_fp="sha256:b1",
)
FILLS = canon_fills([(T, Decimal("248100.00"), 200, Decimal("74.43"))])


def _view(**over: Any) -> SimResultView:
    base: dict[str, Any] = {
        "status": "FILLED",
        "tca_hash": "h1",
        "fills": FILLS,
        "meta": dict(KEY),
    }
    base.update(over)
    return SimResultView(**base)


def test_identical_result_is_skipped() -> None:
    assert decide(_view(), _view(meta=None), KEY)[0] == "SKIP_IDENTICAL"


def test_same_logic_different_tca_is_drift() -> None:
    dec, why = decide(_view(), _view(tca_hash="h2", meta=None), KEY)
    assert dec == "DRIFT"
    assert "tca_hash" in why and "LOGIC_DRIFT" in why


def test_same_logic_different_fills_is_drift() -> None:
    other = canon_fills([(T, Decimal("248200.00"), 200, Decimal("74.46"))])
    dec, why = decide(_view(), _view(fills=other, meta=None), KEY)
    assert dec == "DRIFT"
    assert "fills" in why


def test_same_logic_changed_inputs_is_drift_attributed() -> None:
    stored = _view(meta=dict(KEY, bronze_neo_fp="sha256:OLD"))
    dec, why = decide(stored, _view(tca_hash="h2", meta=None), KEY)
    assert dec == "DRIFT"
    assert "INPUTS_CHANGED[bronze_neo_fp]" in why


def test_bumped_sim_logic_rewrites() -> None:
    stored = _view(meta=dict(KEY, sim_logic="sim-execution-v1"))
    dec, why = decide(stored, _view(tca_hash="h2", meta=None), KEY)
    assert dec == "WRITE"
    assert "sim-execution-v1" in why


def test_legacy_result_without_meta_rewrites_once() -> None:
    assert decide(_view(meta=None), _view(tca_hash="h2", meta=None), KEY)[0] == "WRITE"


def test_unfinished_or_missing_stored_result_writes() -> None:
    assert decide(None, _view(meta=None), KEY)[0] == "WRITE"
    assert decide(_view(status="WORKING", tca_hash=None), _view(meta=None), KEY)[0] == "WRITE"


def test_new_config_partition_writes() -> None:
    stored = _view(meta=dict(KEY, config_hash="cfg0"))
    assert decide(stored, _view(tca_hash="h2", meta=None), KEY)[0] == "WRITE"


def test_canon_fills_matches_db_round_trip() -> None:
    """In-memory Decimal/ICT fills equal NUMERIC(18,2)/UTC rows read back from the DB."""
    mem = canon_fills([(T, Decimal("248100"), 200, Decimal("74.430"))])
    db = canon_fills(
        [
            {
                "ts": T.astimezone(UTC),
                "px": Decimal("248100.00"),
                "qty": 200,
                "fee_vnd": Decimal("74.43"),
            }
        ]
    )
    assert mem == db
