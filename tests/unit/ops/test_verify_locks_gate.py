"""verify_locks must refuse pass when engine stage_run is not ok."""

from __future__ import annotations

import importlib.util
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

_ROOT = Path(__file__).resolve().parents[3]
_SPEC = importlib.util.spec_from_file_location(
    "verify_locks", _ROOT / "scripts" / "verify_locks.py"
)
assert _SPEC and _SPEC.loader
vl = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(vl)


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
