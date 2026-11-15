from __future__ import annotations

from datetime import date
from pathlib import Path

from undercurrent.collector.ssi_manifest import CoverageManifest, DateRange, merge_ranges


def test_merge_adjacent_ranges() -> None:
    ranges = [
        DateRange(date(2026, 1, 1), date(2026, 1, 10)),
        DateRange(date(2026, 1, 11), date(2026, 1, 20)),
    ]
    merged = merge_ranges(ranges)
    assert len(merged) == 1
    assert merged[0].start == date(2026, 1, 1)
    assert merged[0].end == date(2026, 1, 20)


def test_manifest_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "_manifests" / "ssi_daily.json"
    m = CoverageManifest()
    m.add_coverage("AAA", date(2026, 1, 1), date(2026, 1, 31))
    m.save(path)
    m2 = CoverageManifest.load(path)
    assert m2.covered_ranges("AAA")[0].end == date(2026, 1, 31)
