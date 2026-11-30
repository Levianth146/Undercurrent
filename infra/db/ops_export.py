#!/usr/bin/env python3
"""Limited ops export for the public database. Owner-approved allowlist only.

Standard library only; called by dump_public.sh. Usage:
  python3 infra/db/ops_export.py --out DUMP_DIR [--days YYYY-MM-DD,...]

Three tables, and only the columns in ``ALLOWLIST``:
  ops.stage_run  status, finish time, content hashes, and the stale-data marker
                 (``input_fingerprint`` is reduced to ``DIRTY:`` or empty)
  ops.dq_issue   day, type, severity, symbol, source, details (scrubbed)
  ops.audit_log  ENGINE_RUN only: run id and config hash, latest per day and config

The SELECTs read nothing else from these tables except what is reduced here, and each
value is checked again before it is written. Identifier and hash fields must match
their format, otherwise the export stops. In ``details``, a value holding a path, host
name, IP address or token is replaced, and a key naming one is dropped.
"""

from __future__ import annotations

import argparse
import gzip
import ipaddress
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ALLOWLIST: dict[str, tuple[str, ...]] = {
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
STAGE_HASH_KEYS = (
    "run_id",
    "config_hash",
    "bars_hash",
    "metrics_alerts_hash",
    "book_events_alerts_hash",
)
AUDIT_KEYS = ("run_id", "config_hash")
REDACTED = "[redacted]"

_QUERIES = {
    "ops.stage_run": """
SELECT jsonb_build_object(
  'session_date', session_date, 'stage', stage, 'status', status,
  'finished_at', finished_at,
  'input_fingerprint', CASE WHEN input_fingerprint LIKE 'DIRTY:%' THEN 'DIRTY:' ELSE '' END,
  'output_hashes', output_hashes)
FROM ops.stage_run {where} ORDER BY session_date, stage""",
    "ops.dq_issue": """
SELECT jsonb_build_object(
  'session_date', session_date, 'issue_type', issue_type, 'severity', severity,
  'symbol', symbol, 'source', source, 'details', details)
FROM ops.dq_issue {where} ORDER BY issue_id""",
    # The public API only needs the latest run of each day and config (module B integrity).
    "ops.audit_log": """
SELECT jsonb_build_object(
  'action', action, 'entity', entity, 'entity_id', entity_id,
  'after_state', jsonb_build_object(
    'run_id', after_state->>'run_id', 'config_hash', after_state->>'config_hash'))
FROM (
  SELECT DISTINCT ON (entity_id, after_state->>'config_hash')
         action, entity, entity_id, after_state
  FROM ops.audit_log
  WHERE action = 'ENGINE_RUN' AND entity = 'session_date' {and_entity}
  ORDER BY entity_id, after_state->>'config_hash', ts DESC, log_id DESC
) latest""",
}

_DATE = r"\d{4}-\d{2}-\d{2}"
_HASH = r"(sha256:)?[0-9a-f]{12,64}"
_FORMATS = {
    "session_date": _DATE,
    "entity_id": _DATE,
    "stage": r"ssi|ingest|engine",
    "status": r"ok|error|skipped|running",
    "finished_at": _DATE + r"T[0-9:.]+([+-]\d{2}:\d{2}|Z)?",
    "input_fingerprint": r"(DIRTY:)?",
    "issue_type": r"[A-Z0-9_]{1,64}",
    "severity": r"INFO|WARN|ERROR",
    "symbol": r"[A-Z0-9_]{1,20}",
    "source": r"[a-z0-9_]{1,32}",
    "action": r"ENGINE_RUN",
    "entity": r"session_date",
    "run_id": r"(REPLAY|LIVE)-[0-9A-Za-z-]{1,100}",
    "config_hash": _HASH,
    "bars_hash": _HASH,
    "metrics_alerts_hash": _HASH,
    "book_events_alerts_hash": _HASH,
}
_NULLABLE = frozenset({"finished_at", "symbol"})

_PATTERNS = {
    # Any slash or backslash: file paths and URLs. DQ text has no other use for them.
    "path": re.compile(r"[/\\]"),
    "file": re.compile(r"\.(jsonl|zst|json|parquet|log|env|pem|key|csv|ya?ml|py|sh)\b", re.I),
    "host": re.compile(
        r"\blocalhost\b|\bip-\d+(-\d+){3}\b|\b([a-z0-9-]+\.)+[a-z]{2,}\b", re.I
    ),
    "ipv4": re.compile(r"(?<![\d.])(\d{1,3}\.){3}\d{1,3}(?![\d.])"),
    "token": re.compile(
        r"\beyJ[A-Za-z0-9_-]{6,}|\b(bearer|basic)\s+\S{8,}"
        r"|\b(?=[A-Za-z0-9_+=-]*\d)(?=[A-Za-z0-9_+=-]*[A-Za-z])[A-Za-z0-9_+=-]{32,}",
        re.I,
    ),
}
_IPV6_CANDIDATE = re.compile(r"[0-9a-fA-F]*:[0-9a-fA-F:]*:[0-9a-fA-F]*")
_SENSITIVE_KEY = re.compile(
    r"(^|_)(file|files|path|dir|host|hostname|url|uri|ip|addr|address|token|secret|"
    r"password|authorization|cookie|key|account|user|ref)($|_)",
    re.I,
)


class ExportError(RuntimeError):
    """A row cannot be exported safely. Messages name the column, never the value."""


def violations(text: str) -> list[str]:
    """Names of the forbidden patterns found in ``text``."""
    found = [name for name, pattern in _PATTERNS.items() if pattern.search(text)]
    for candidate in _IPV6_CANDIDATE.findall(text):
        try:
            ipaddress.IPv6Address(candidate)
        except ValueError:
            continue
        found.append("ipv6")
        break
    return found


def scrub(value: Any) -> Any:
    """Copy of a JSON value without forbidden content."""
    if isinstance(value, dict):
        return {
            k: scrub(v)
            for k, v in value.items()
            if not _SENSITIVE_KEY.search(k) and not violations(k)
        }
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, str) and violations(value):
        return REDACTED
    return value


def strings(value: Any) -> Iterator[str]:
    """Every string in a JSON value, dict keys included."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)
    elif isinstance(value, str):
        yield value


def _check(column: str, value: Any) -> Any:
    if value is None and column in _NULLABLE:
        return None
    if not isinstance(value, str) or not re.fullmatch(_FORMATS[column], value):
        raise ExportError(f"column {column}: value does not have the expected format")
    return value


def _identity(blob: Any, keys: tuple[str, ...]) -> dict[str, str]:
    src = blob if isinstance(blob, dict) else {}
    return {k: _check(k, src[k]) for k in keys if src.get(k) is not None}


def clean_row(table: str, row: dict[str, Any]) -> dict[str, Any]:
    """One source row reduced to the allowlisted columns, in allowlist order."""
    columns = ALLOWLIST[table]
    if set(row) != set(columns):
        raise ExportError(f"{table}: columns differ from the allowlist")
    out: dict[str, Any] = {}
    for column in columns:
        value = row[column]
        if column == "details":
            out[column] = None if value is None else scrub(value)
        elif column == "output_hashes":
            out[column] = _identity(value, STAGE_HASH_KEYS)
        elif column == "after_state":
            out[column] = _identity(value, AUDIT_KEYS)
        elif column == "input_fingerprint":
            marker = "DIRTY:" if str(value or "").startswith("DIRTY:") else ""
            out[column] = _check(column, marker)
        else:
            out[column] = _check(column, value)
    return out


def copy_line(values: list[Any]) -> str:
    """One line of PostgreSQL COPY text format."""
    fields = []
    for value in values:
        if value is None:
            fields.append("\\N")
            continue
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        text = str(value).replace("\\", "\\\\").replace("\t", "\\t")
        fields.append(text.replace("\n", "\\n").replace("\r", "\\r"))
    return "\t".join(fields) + "\n"


def _source_rows(sql: str) -> Iterator[dict[str, Any]]:
    env = os.environ
    cmd = [
        "docker",
        "exec",
        "-i",
        env.get("SOURCE_CONTAINER", "undercurrent-db-1"),
        "psql",
        "-X",
        "-q",
        "-At",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        env.get("SOURCE_USER", "undercurrent"),
        "-d",
        env.get("SOURCE_DB", "undercurrent"),
    ]
    # jsonb text is always one line, so each output line is one row.
    cmd += ["-c", "SET default_transaction_read_only = on", "-c", sql]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as proc:
        assert proc.stdout
        for line in proc.stdout:
            yield json.loads(line)
    if proc.returncode != 0:
        raise ExportError("source query failed")


def export(out: Path, *, days: list[str] | None) -> None:
    """Write data/ops_*.copy.gz and ops_manifest.tsv under ``out``; ``days`` None = all."""
    where = and_entity = ""
    if days is not None:
        if not days or not all(re.fullmatch(_DATE, d) for d in days):
            raise ExportError("--days must be a list of YYYY-MM-DD")
        listed = ",".join(f"'{d}'" for d in days)
        where = f"WHERE session_date IN ({listed})"
        and_entity = f"AND entity_id IN ({listed})"
    manifest = []
    for table, columns in ALLOWLIST.items():
        name = f"data/ops_{table.split('.')[1]}.copy.gz"
        rows = size = 0
        sql = _QUERIES[table].format(where=where, and_entity=and_entity)
        with gzip.open(out / name, "wb", compresslevel=1) as fh:
            for source in _source_rows(sql):
                cleaned = clean_row(table, source)
                data = copy_line([cleaned[c] for c in columns]).encode()
                fh.write(data)
                rows += 1
                size += len(data)
        print(f"  {table} ({rows} rows, limited columns)")
        manifest.append(f"{name}\t{table}\t{','.join(columns)}\t{rows}\t{size}\n")
    (out / "ops_manifest.tsv").write_text("".join(manifest), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--days", help="comma-separated session dates")
    args = ap.parse_args()
    try:
        export(args.out, days=args.days.split(",") if args.days is not None else None)
    except ExportError as exc:
        print(f"error: ops export refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
