from __future__ import annotations

from datetime import date

from undercurrent.collector.ssi_manifest import CoverageManifest
from undercurrent.collector.ssi_planner import WindowReason, plan_windows


def test_gaps_and_overlap_reasons() -> None:
    m = CoverageManifest()
    # covered mid range; gaps on both sides
    m.add_coverage("AAA", date(2026, 2, 1), date(2026, 2, 28))
    windows = plan_windows(
        symbol="AAA",
        kind="equity",
        target_start=date(2026, 1, 1),
        target_end=date(2026, 3, 31),
        manifest=m,
    )
    reasons = {w.reason for w in windows}
    assert WindowReason.GAP in reasons
    assert WindowReason.OVERLAP in reasons
