"""Limited public ops export: exported columns == allowlist, no forbidden values.

The owner approved exactly these columns. Changing ``ALLOWLIST`` needs a new approval.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]

APPROVED = {
    "ops.stage_run": (
        "session_date",
        "stage",
        "status",
        "finished_at",
        "input_fingerprint",
        "output_hashes",
    ),
    "ops.dq_issue": ("session_date", "issue_type", "severity", "symbol", "source", "details"),
    "ops.audit_log": ("action", "entity", "entity_id", "after_state"),
}
_SHA = "a" * 64
_RUN_ID = "REPLAY-2026-11-27-ef221fdcc92e-01676cf362e2"
_JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJlLXZhbHVlLTEyMzQ"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ops_export", ROOT / "infra/db/ops_export.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ox = _load()


def _stage_row(**over: Any) -> dict[str, Any]:
    row = {
        "session_date": "2026-11-27",
        "stage": "engine",
        "status": "ok",
        "finished_at": "2026-11-27T16:00:00.5+07:00",
        "input_fingerprint": "sha256:" + _SHA,
        "output_hashes": {
            "run_id": _RUN_ID,
            "config_hash": _SHA,
            "bars_hash": "sha256:" + _SHA,
            "metrics_alerts_hash": _SHA,
            "book_events_alerts_hash": _SHA,
            "inputs": {"ledger_state_hash": "sha256:" + _SHA},
            "error": "FileNotFoundError: /home/someone/bronze/x.zst",
        },
    }
    return {**row, **over}


def test_allowlist_is_exactly_what_the_owner_approved() -> None:
    assert ox.ALLOWLIST == APPROVED


def test_stage_run_keeps_only_status_finish_hashes_and_stale_marker() -> None:
    out = ox.clean_row("ops.stage_run", _stage_row())
    assert tuple(out) == APPROVED["ops.stage_run"]
    assert out["input_fingerprint"] == ""
    assert set(out["output_hashes"]) == {
        "run_id",
        "config_hash",
        "bars_hash",
        "metrics_alerts_hash",
        "book_events_alerts_hash",
    }


def test_stage_run_stale_marker_survives_without_the_fingerprint() -> None:
    out = ox.clean_row("ops.stage_run", _stage_row(input_fingerprint="DIRTY:sha256:" + _SHA))
    assert out["input_fingerprint"] == "DIRTY:"


def test_audit_keeps_only_engine_run_identity() -> None:
    row = {
        "action": "ENGINE_RUN",
        "entity": "session_date",
        "entity_id": "2026-11-27",
        "after_state": {"run_id": _RUN_ID, "config_hash": _SHA, "git_sha": "abc", "mode": "x"},
    }
    out = ox.clean_row("ops.audit_log", row)
    assert out["after_state"] == {"run_id": _RUN_ID, "config_hash": _SHA}


@pytest.mark.parametrize(
    "action", ["PRETRADE", "CYCLE_RUN", "SIM_ORDER_SUBMIT", "PORTFOLIO_RESET", "INGEST"]
)
def test_other_audit_actions_are_refused(action: str) -> None:
    row = {"action": action, "entity": "session_date", "entity_id": "2026-11-27", "after_state": {}}
    with pytest.raises(ox.ExportError):
        ox.clean_row("ops.audit_log", row)


@pytest.mark.parametrize("table", sorted(APPROVED))
def test_a_column_outside_the_allowlist_is_refused(table: str) -> None:
    row = {c: None for c in APPROVED[table]} | {"run_id": _RUN_ID}
    with pytest.raises(ox.ExportError, match="columns"):
        ox.clean_row(table, row)


@pytest.mark.parametrize(
    "value",
    [
        "bronze/2026-11-16/NEO/type-2-09.jsonl.zst",
        "/home/someone/Undercurrent/.env",
        "D:\\Projects\\x",
        "stockInfo-10.jsonl.zst",
        "connect to 203.0.113.7 refused",
        "peer 2001:db8::1 reset",
        "peer fe80:0:0:0:200:5eff:fe00:5301",
        "api.example-host.com timed out",
        "localhost:8000",
        "ip-10-0-12-34",
        "https://example.org/x?y=1",
        "owner@example.org",
        f"Bearer {_JWT}",
        _JWT,
        "key AKIAABCDEFGHIJKLMNOP1234567890ABCD",
    ],
)
def test_forbidden_values_are_scrubbed(value: str) -> None:
    assert ox.violations(value)
    cleaned = ox.scrub({"message": value, "nested": [{"note": value}], "n": 3})
    assert cleaned == {"message": ox.REDACTED, "nested": [{"note": ox.REDACTED}], "n": 3}


@pytest.mark.parametrize(
    "value",
    [
        "holding weight 41.8% exceeds reject cap 30%",
        "2026-11-16T09:00:30.059649+07:00",
        "22008000000.00",
        "indexMinute",
        "CLOSED",
        "C",
    ],
)
def test_ordinary_dq_values_are_kept(value: str) -> None:
    assert ox.violations(value) == []
    assert ox.scrub({"v": value}) == {"v": value}


@pytest.mark.parametrize(
    "key", ["bronze_file", "path", "host", "url", "client_ip", "access_token", "password"]
)
def test_sensitive_keys_are_dropped_whatever_they_hold(key: str) -> None:
    assert ox.scrub({key: "plain", "seq": 1}) == {"seq": 1}


def test_forbidden_dict_keys_are_dropped() -> None:
    assert ox.scrub({"by_topic": {"a/b": 1, "indexMinute": 2}}) == {"by_topic": {"indexMinute": 2}}


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("symbol", "../../etc/passwd"),
        ("source", "host.example.com"),
        ("issue_type", "see /var/log"),
        ("severity", "10.0.0.1"),
    ],
)
def test_a_bad_identifier_column_fails_the_export(column: str, value: str) -> None:
    row = {
        "session_date": "2026-11-27",
        "issue_type": "STALE_REGRESS",
        "severity": "INFO",
        "symbol": "VIC",
        "source": "pipeline",
        "details": {},
    }
    with pytest.raises(ox.ExportError, match=column):
        ox.clean_row("ops.dq_issue", row | {column: value})


@pytest.mark.parametrize("key", ["run_id", "config_hash", "bars_hash"])
def test_a_hash_field_holding_something_else_fails_the_export(key: str) -> None:
    row = _stage_row()
    row["output_hashes"][key] = "/home/someone/x"
    with pytest.raises(ox.ExportError):
        ox.clean_row("ops.stage_run", row)


def test_copy_text_escapes_and_nulls() -> None:
    assert ox.copy_line([None, "a\tb\\c\n", {"k": "v"}]) == '\\N\ta\\tb\\\\c\\n\t{"k":"v"}\n'


def _local_db_running() -> bool:
    if not shutil.which("docker"):
        return False
    r = subprocess.run(
        ["docker", "inspect", "-f", "{{.State.Running}}", "undercurrent-db-1"],
        capture_output=True,
        text=True,
        check=False,
    )
    return r.stdout.strip() == "true"


def _unescape(field: str) -> str | None:
    if field == "\\N":
        return None
    table = {"t": "\t", "n": "\n", "r": "\r", "\\": "\\"}
    out, chars = [], iter(field)
    for c in chars:
        out.append(table[next(chars)] if c == "\\" else c)
    return "".join(out)


@pytest.mark.skipif(not _local_db_running(), reason="needs the local database container")
def test_real_export_has_only_allowlisted_columns_and_clean_values(tmp_path: Path) -> None:
    """Runs the real export (read-only) and inspects every exported value."""
    import gzip

    (tmp_path / "data").mkdir()
    ox.export(tmp_path, days=None)
    manifest = (tmp_path / "ops_manifest.tsv").read_text().splitlines()
    seen: dict[str, int] = {}
    for line in manifest:
        file, table, cols, rows, _bytes = line.split("\t")
        assert tuple(cols.split(",")) == APPROVED[table]
        n = 0
        with gzip.open(tmp_path / file, "rt", encoding="utf-8") as fh:
            for raw in fh:
                n += 1
                fields = [_unescape(f) for f in raw.rstrip("\n").split("\t")]
                assert len(fields) == len(APPROVED[table])
                row: dict[str, Any] = dict(zip(APPROVED[table], fields, strict=True))
                for column in ("details", "output_hashes", "after_state"):
                    if row.get(column) is not None:
                        row[column] = json.loads(row[column])
                if table == "ops.audit_log":
                    assert row["action"] == "ENGINE_RUN"
                    assert set(row["after_state"]) <= set(ox.AUDIT_KEYS)
                if table == "ops.stage_run":
                    assert row["input_fingerprint"] in ("", "DIRTY:", None)
                    assert set(row["output_hashes"]) <= set(ox.STAGE_HASH_KEYS)
                    date.fromisoformat(row["session_date"])
                if table == "ops.dq_issue":
                    for key, value in row.items():
                        for text in ox.strings(value):
                            assert ox.violations(text) == [], (key, n)
        assert n == int(rows)
        seen[table] = n
    assert set(seen) == set(APPROVED)
