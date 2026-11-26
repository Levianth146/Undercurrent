"""Shared Playwright viewports for F009 — includes owner laptop chrome sizes.

Primary owner viewport: 1146×600 CSS px (1432 physical at Windows 125% scaling).
"""

from __future__ import annotations

VIEWPORTS: list[dict[str, int | str]] = [
    {"width": 1146, "height": 600, "tag": "1146"},  # PRIMARY — owner real viewport
    {"width": 1366, "height": 768, "tag": "1366"},
    {"width": 1920, "height": 1080, "tag": "1920"},
]
