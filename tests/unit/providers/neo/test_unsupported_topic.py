"""Review fix #5: indexMinute → UNSUPPORTED_TOPIC aggregate, not MALFORMED."""

from __future__ import annotations

import base64
import json
from datetime import date
from pathlib import Path

from undercurrent.dq.checks.core import finalize_unsupported_topic_issues
from undercurrent.dq.state import IngestState
from undercurrent.providers.neo.decode import DecodeUnsupported, decode_frame
from undercurrent.store.ingest import run_ingest

SLICE = Path("tests/fixtures/neo/bronze_slice_2026-11-16")


def test_index_minute_decode_unsupported() -> None:
    line = next(
        json.loads(x)
        for x in Path("tests/fixtures/neo/ws_frames_2026-11-16.jsonl").read_text().splitlines()
        if x.strip() and json.loads(x).get("topic") == "indexMinute"
    )
    raw = base64.b64decode(line["payload_b64"])
    result = decode_frame(raw)
    assert isinstance(result, DecodeUnsupported)
    assert result.topic == "indexMinute"

    state = IngestState()
    state.note_unsupported(result.topic)
    state.note_unsupported(result.topic)
    issues = finalize_unsupported_topic_issues(state, session_date=date(2026, 11, 16))
    assert len(issues) == 1
    assert issues[0].issue_type == "UNSUPPORTED_TOPIC"
    assert issues[0].severity == "INFO"
    assert issues[0].details["count"] == 2
    assert issues[0].details["by_topic"]["indexMinute"] == 2


def test_ingest_slice_unsupported_not_malformed() -> None:
    _code, state, issues, _t = run_ingest(
        session_date="2026-11-16", bronze_root=SLICE, dry_run=True
    )
    types = {i.issue_type for i in issues}
    assert "UNSUPPORTED_TOPIC" in types
    unsupported = [i for i in issues if i.issue_type == "UNSUPPORTED_TOPIC"]
    assert len(unsupported) == 1
    assert unsupported[0].details["by_topic"].get("indexMinute", 0) > 0
    # indexMinute must not inflate MALFORMED decode count beyond real decode failures
    assert "indexMinute" not in str(
        [i.details for i in issues if i.issue_type == "MALFORMED"]
    )
