"""book_inspect accepts stockInfo + legacy type-2 topics via fixed fixture."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from undercurrent.analytics.book_inspect import inspect_event
from undercurrent.providers.neo.topics import stock_info_bronze_topics

FIXTURE = Path("tests/fixtures/analytics/book_inspect_topics.json")


@pytest.fixture(scope="module")
def topic_cases() -> list[dict]:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return list(payload["cases"])


def test_stock_info_topics_cover_both_eras() -> None:
    topics = stock_info_bronze_topics()
    assert "stockInfo" in topics and "type-2" in topics


@pytest.mark.parametrize("case_idx", [0, 1])
def test_book_inspect_nonempty_on_both_topic_eras(
    topic_cases: list[dict], case_idx: int
) -> None:
    case = topic_cases[case_idx]
    topics = stock_info_bronze_topics()
    assert case["bronze_topic"] in topics

    event = case["event"]
    snaps = case["snapshots"]
    assert event is not None
    assert snaps, f"empty fixture snaps for {case['session_date']}"

    md = inspect_event(event=event, snapshots=snaps, pad_sec=5.0)
    assert "| time_hcm |" in md
    data_rows = [
        ln
        for ln in md.splitlines()
        if ln.startswith("|") and "time_hcm" not in ln and "---" not in ln
    ]
    assert data_rows, md
