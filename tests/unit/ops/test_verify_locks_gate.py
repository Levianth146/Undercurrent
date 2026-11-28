"""verify_locks must refuse pass when engine stage_run is not ok."""

from __future__ import annotations

import importlib.util
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

_ROOT = Path(__file__).resolve().parents[3]
_SPEC = importlib.util.spec_from_file_location(
    "verify_locks", _ROOT / "scripts" / "verify_locks.py"
)
assert _SPEC and _SPEC.loader
vl = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(vl)


def test_check_module_logic_mismatch() -> None:
    fails = vl._check_module_logic(
        {"MODULE_LOGIC_A": "foreign-flow-v4", "MODULE_LOGIC_B": "book-integrity-v7"}
    )
    assert any("MODULE_LOGIC_A" in f for f in fails)


def test_hash_drift_while_logic_unchanged() -> None:
    logic = {"A": "foreign-flow-v5", "B": "book-integrity-v7"}
    with patch.object(vl, "MODULE_LOGIC_VERSION", logic):
        msg = vl._hash_drift_while_logic_unchanged(
            day="2026-11-19",
            key="metrics_alerts_hash",
            got="aaa",
            expect="bbb",
            locks={"MODULE_LOGIC_A": "foreign-flow-v5"},
        )
    assert msg is not None
    assert "unchanged" in msg
    assert "BEFORE re-lock" in msg


def test_hash_drift_ok_to_mention_mismatch_when_logic_already_bumped() -> None:
    logic = {"A": "foreign-flow-v5", "B": "book-integrity-v7"}
    with patch.object(vl, "MODULE_LOGIC_VERSION", logic):
        msg = vl._hash_drift_while_logic_unchanged(
            day="2026-11-19",
            key="metrics_alerts_hash",
            got="aaa",
            expect="bbb",
            locks={"MODULE_LOGIC_A": "foreign-flow-v4"},
        )
    assert msg == "2026-11-19: metrics_alerts_hash mismatch"


def test_check_stage_ok_rejects_error() -> None:
    conn = MagicMock()
    with patch.object(
        vl,
        "get_stage_run",
        return_value={
            "status": "error",
            "output_hashes": {"error": "marked_failed_after_crash"},
        },
    ):
        ok, reason = vl._check_stage_ok(conn, date(2026, 11, 18))
    assert ok is False
    assert "error" in reason
    assert "marked_failed_after_crash" in reason


def test_main_fails_without_comparing_hashes_when_stage_error() -> None:
    locks = {
        "config_hash": "abc",
        "2026-11-18": {
            "bars_hash": "sha256:x",
            "metrics_alerts_hash": "y",
            "book_events_alerts_hash": "z",
        },
    }
    eng = MagicMock()
    conn = MagicMock()
    eng.connect.return_value.__enter__.return_value = conn

    with (
        patch.object(vl, "_load_locks", return_value=locks),
        patch.object(vl, "_pull_reprice_from_baseline", return_value={}),
        patch.object(vl, "make_engine", return_value=eng),
        patch.object(vl, "config_hash", return_value="abc"),
        patch.object(
            vl,
            "_check_stage_ok",
            return_value=(False, "engine status=error error=marked_failed_after_crash"),
        ),
        patch.object(vl, "_hashes_for_day") as hashes,
    ):
        code = vl.main(["--dates", "2026-11-18"])
    assert code == 1
    hashes.assert_not_called()


# --- 2026-11-26 lock-drift fixes: attribution, hard config/scheme gate, refuse partial runs ---

_INPUTS = {
    "config_hash": "cfg1",
    "bronze_neo_fp": "sha256:b1",
    "adv_sigma_window_hash": "sha256:s1",
    "ledger_state_hash": "sha256:l1",
}


def test_classify_inputs_changed_names_keys() -> None:
    lock_day = {"inputs": dict(_INPUTS)}
    cur = dict(_INPUTS, adv_sigma_window_hash="sha256:s2")
    assert vl._classify_mismatch(lock_day, cur) == "INPUTS_CHANGED[adv_sigma_window_hash]"


def test_classify_logic_drift_when_inputs_identical() -> None:
    assert vl._classify_mismatch({"inputs": dict(_INPUTS)}, dict(_INPUTS)) == "LOGIC_DRIFT"


def test_classify_unattributed_for_legacy_lock() -> None:
    assert vl._classify_mismatch({"bars_hash": "x"}, dict(_INPUTS)) == "UNATTRIBUTED"


def test_global_gate_config_mismatch_is_hard_fail() -> None:
    fails = vl._check_global({"config_hash": "aaa", "hash_scheme": 2}, live_cfg="bbb")
    assert any("config_hash" in f for f in fails)


def test_global_gate_hash_scheme_mismatch_is_hard_fail() -> None:
    # legacy lock without hash_scheme == scheme 1
    fails = vl._check_global({"config_hash": "aaa"}, live_cfg="aaa")
    assert any("hash_scheme" in f for f in fails)
    assert vl._check_global({"config_hash": "aaa", "hash_scheme": 2}, live_cfg="aaa") == []


def test_provenance_refuses_reused_and_partial_runs() -> None:
    full = {"bar_reuse": False, "modules": "A,B,bars,sim"}
    assert vl._provenance_problem(full) is None
    assert "reused" in (vl._provenance_problem(dict(full, bar_reuse=True)) or "")
    assert "partial" in (vl._provenance_problem(dict(full, modules="A")) or "")
    assert "partial" in (
        vl._provenance_problem(dict(full, book_events_alerts_hash="skipped")) or ""
    )
    assert "unknown" in (vl._provenance_problem({}) or "")


def test_lock_entry_from_reused_run_fails_verification() -> None:
    locks = {
        "config_hash": "abc",
        "hash_scheme": 2,
        "2026-11-19": {
            "bars_hash": "sha256:x",
            "metrics_alerts_hash": "y",
            "book_events_alerts_hash": "z",
            "inputs": dict(_INPUTS),
            "provenance": {"bar_reuse": True, "modules": "A"},
        },
    }
    fails = vl._check_lock_entry_provenance("2026-11-19", locks["2026-11-19"])
    assert fails and "reused" in fails[0]


def test_candidate_refuses_reused_run() -> None:
    entry, why = vl._candidate_entry(
        hashes={
            "bars_hash": "sha256:x",
            "metrics_alerts_hash": "y",
            "book_events_alerts_hash": "z",
        },
        inputs=dict(_INPUTS),
        provenance={"bar_reuse": True, "modules": "A,B,bars,sim", "run_id": "R"},
    )
    assert entry is None
    assert why and "reused" in why


def test_candidate_has_input_block_for_full_run() -> None:
    entry, why = vl._candidate_entry(
        hashes={
            "bars_hash": "sha256:x",
            "metrics_alerts_hash": "y",
            "book_events_alerts_hash": "z",
        },
        inputs=dict(_INPUTS),
        provenance={"bar_reuse": False, "modules": "A,B,bars,sim", "run_id": "R"},
    )
    assert why is None and entry is not None
    assert entry["inputs"] == _INPUTS
    assert entry["provenance"]["bar_reuse"] is False


# --- tca_order_* gate (sim immutability, 2026-11-26) ---


def test_tca_lock_match_passes() -> None:
    locks = {"MODULE_LOGIC_SIM": "sim-execution-v2", "tca_order_42": "aaa"}
    cur = {42: {"tca_hash": "aaa", "sim_logic": "sim-execution-v2"}}
    assert vl._tca_failures(locks, cur, live_sim="sim-execution-v2") == []


def test_tca_drift_while_sim_logic_unchanged_requires_bump() -> None:
    locks = {"MODULE_LOGIC_SIM": "sim-execution-v2", "tca_order_42": "aaa"}
    cur = {42: {"tca_hash": "bbb", "sim_logic": "sim-execution-v2"}}
    fails = vl._tca_failures(locks, cur, live_sim="sim-execution-v2")
    assert fails and "unchanged" in fails[0] and "tca_order_42" in fails[0]


def test_tca_missing_or_not_from_live_sim_logic_fails() -> None:
    locks = {"MODULE_LOGIC_SIM": "sim-execution-v2", "tca_order_42": "aaa", "tca_order_43": "c"}
    cur = {42: None, 43: {"tca_hash": "c", "sim_logic": None}}
    fails = vl._tca_failures(locks, cur, live_sim="sim-execution-v2")
    assert any("tca_order_42" in f and "missing" in f for f in fails)
    assert any("tca_order_43" in f and "sim logic" in f for f in fails)


def test_tca_lock_sim_logic_mismatch_is_global_fail() -> None:
    fails = vl._check_module_logic({"MODULE_LOGIC_SIM": "sim-execution-v1"})
    assert any("MODULE_LOGIC_SIM" in f for f in fails)


def test_candidate_tca_refuses_results_not_from_live_logic() -> None:
    locks = {"tca_order_42": "old", "tca_order_43": "old43"}
    cur = {
        42: {"tca_hash": "new42", "sim_logic": "sim-execution-v2"},
        43: {"tca_hash": "x", "sim_logic": None},
    }
    out, refused = vl._candidate_tca(locks, cur, live_sim="sim-execution-v2")
    assert out == {"MODULE_LOGIC_SIM": "sim-execution-v2", "tca_order_42": "new42"}
    assert refused and "tca_order_43" in refused[0]


def test_stored_rows_are_converted_to_engine_representation() -> None:
    """DB rows come back as UTC datetimes, Decimal book prices and JSON-text details."""
    utc = datetime(2026, 11, 23, 2, 15, tzinfo=UTC)
    [row] = vl._engine_representation(
        [{"ts": utc, "ended_at": None, "price": Decimal("19500.00"), "qty": 100,
          "details": '{"ru": 0.5, "warmup": []}'}]
    )
    assert row["ts"].isoformat() == "2026-11-23T09:15:00+07:00"
    assert (row["price"], type(row["price"])) == (19500.0, float)
    assert row["details"] == {"ru": 0.5, "warmup": []}
    assert (row["qty"], row["ended_at"]) == (100, None)
    # already-converted values pass through
    assert vl._engine_representation([row]) == [row]


def test_bars_logic_is_gated_and_attributed() -> None:
    live = {"A": "foreign-flow-v6", "B": "book-integrity-v7", "bars": "bars-v2"}
    with patch.object(vl, "MODULE_LOGIC_VERSION", live):
        fails = vl._check_module_logic({"MODULE_LOGIC_BARS": "bars-v1"})
        unchanged = vl._hash_drift_while_logic_unchanged(
            day="2026-11-19", key="bars_hash", got="a", expect="b",
            locks={"MODULE_LOGIC_BARS": "bars-v2"},
        )
        bumped = vl._hash_drift_while_logic_unchanged(
            day="2026-11-19", key="bars_hash", got="a", expect="b",
            locks={"MODULE_LOGIC_BARS": "bars-v1"},
        )
    assert any("MODULE_LOGIC_BARS" in f for f in fails)
    assert unchanged is not None and "unchanged" in unchanged
    assert bumped == "2026-11-19: bars_hash mismatch"


def test_lock_status_shows_the_bars_logic_row_once_locked() -> None:
    from undercurrent.ops.lock_status import lock_status_rows

    [row] = lock_status_rows(MagicMock(), {"MODULE_LOGIC_BARS": "bars-v1"},
                             engine_config_hash=None)
    assert (row["ref"], row["status"], row["expected"], row["actual"]) == (
        "bars", "mismatch", "v1", "v2")
