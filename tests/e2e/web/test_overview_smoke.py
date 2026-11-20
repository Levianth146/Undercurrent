"""Playwright stub — opens overview when WEB_BASE_URL set; otherwise skips."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("playwright")


@pytest.mark.e2e_web
def test_overview_smoke(page) -> None:  # type: ignore[no-untyped-def]
    base = os.environ.get("WEB_BASE_URL")
    if not base:
        pytest.skip("WEB_BASE_URL not set")
    page.goto(base)
    page.wait_for_selector("text=Undercurrent", timeout=10_000)
