"""Shared Playwright viewports for F009 — includes owner laptop chrome sizes."""

from __future__ import annotations

VIEWPORTS: list[dict[str, int | str]] = [
    {"width": 1366, "height": 768, "tag": "1366"},
    {"width": 1430, "height": 650, "tag": "1430"},
    {"width": 1440, "height": 900, "tag": "1440"},
    {"width": 1920, "height": 1080, "tag": "1920"},
]
