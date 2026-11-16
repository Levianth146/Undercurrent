from __future__ import annotations

import json
from pathlib import Path

import jsonschema

SCHEMA = Path("specs/002-normalize-dq-store/contracts/dq-report.schema.json")


def test_sample_report_validates() -> None:
    sample = {
        "session_date": "2026-11-16",
        "run_id": "TEST",
        "coverage": {
            "frames_seen": 10,
            "silver_written": 5,
            "malformed_decode": 0,
            "stale_regress": 1,
            "suppressed_identical": 3,
        },
        "latency": {"n": 0, "p50_ms": None, "p95_ms": None, "p99_ms": None},
        "issues": [{"issue_type": "STALE_REGRESS", "severity": "WARN", "count": 1}],
        "duplicates": [
            {"symbol": "FPT", "suppressed": 3, "total": 10, "ratio": 0.3, "severity": "INFO"}
        ],
    }
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.validate(sample, schema)
