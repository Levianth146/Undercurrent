"""Guards for the public database: never dump ops, grant only SELECT, stubs match schema."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "infra" / "db"


def _planned() -> dict[str, str]:
    lines = (DB / "public_tables.txt").read_text().splitlines()
    pairs = (ln.split() for ln in lines if ln.strip() and not ln.startswith("#"))
    return {table: mode for table, mode in pairs}


def _columns(sql: str, table: str) -> str:
    """CREATE TABLE body without comments or layout, for comparison."""
    body = re.search(rf"CREATE TABLE {re.escape(table)} \((.*?)\n\);", sql, re.S)
    assert body, table
    return " ".join(re.sub(r"--[^\n]*", "", body[1]).split())


def test_dump_plan_has_no_ops_table() -> None:
    assert _planned()
    assert not [t for t in _planned() if t.startswith("ops.")]


def test_dump_script_never_passes_ops_to_pg_dump() -> None:
    script = (DB / "dump_public.sh").read_text()
    assert not re.search(r"(-t|-n|--table|--schema)[ =]['\"]?ops", script)
    assert not re.search(r"(FROM|COPY)\s+ops\.", script)
    assert "ops table" in (DB / "lib.sh").read_text()


def test_ops_stubs_match_schema_and_hold_no_data() -> None:
    schema = (ROOT / "docs" / "schema.sql").read_text()
    stub = (DB / "ops_stub.sql").read_text()
    assert not re.search(r"\b(INSERT|COPY)\b", stub)
    for table in ("ops.audit_log", "ops.dq_issue", "ops.stage_run", "ops.conn_event"):
        assert _columns(stub, table) == _columns(schema, table)


def test_readonly_role_grants_only_select() -> None:
    sql = re.sub(r"--[^\n]*", "", (DB / "readonly_role.sql").read_text())
    privileges = set(re.findall(r"\bGRANT\s+([A-Z]+)", sql))
    assert privileges == {"CONNECT", "USAGE", "SELECT"}
    assert "default_transaction_read_only = on" in sql
    assert not re.search(r"PASSWORD\s+'[^:]", sql)


def test_every_table_the_audit_reports_is_planned_or_an_empty_ops_stub() -> None:
    audit = (ROOT / "docs" / "PUBLIC_API_AUDIT.md").read_text()
    rows = "\n".join(ln for ln in audit.splitlines() if re.match(r"\| (GET|POST) \|", ln))
    schemas = "ref|mkt|flow|deriv|analytics|exec|risk|ops"
    read = set(re.findall(rf"\b((?:{schemas})\.[a-z_0-9]+)\b", rows))
    stubs = set(re.findall(r"CREATE TABLE (ops\.[a-z_]+)", (DB / "ops_stub.sql").read_text()))
    assert read - set(_planned()) - stubs == set()
