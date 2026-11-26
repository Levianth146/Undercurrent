"""Insight layer — one place for every quick-read sentence (FORMULAS-aligned).

Every sentence must be derivable from the numbers shown next to it. Callers:
`quick_read.foreign_quick_read`, `book_quick_read`, `pretrade_quick_read`,
`order_detail_quick_read`, plus batch/overview helpers.
"""

from __future__ import annotations

from undercurrent.api.insight.batch import batch_conclusion, bucket_label, human_run_label
from undercurrent.api.insight.book import book_insight
from undercurrent.api.insight.direction import (
    assert_verb_matches_amount,
    class_direction,
    enrich_book_payload_explains,
    enrich_foreign_alert_explain,
    enrich_ranking_alert_explains,
    explain_alert_direction,
    labelled_cusum,
    signed_window_amount,
    verb_from_amount,
)
from undercurrent.api.insight.foreign import foreign_insight
from undercurrent.api.insight.pack import InsightPack, pack
from undercurrent.api.insight.pretrade import pretrade_insight
from undercurrent.api.insight.tca import order_detail_insight

__all__ = [
    "InsightPack",
    "assert_verb_matches_amount",
    "batch_conclusion",
    "book_insight",
    "bucket_label",
    "class_direction",
    "enrich_book_payload_explains",
    "enrich_foreign_alert_explain",
    "enrich_ranking_alert_explains",
    "explain_alert_direction",
    "foreign_insight",
    "human_run_label",
    "labelled_cusum",
    "order_detail_insight",
    "pack",
    "pretrade_insight",
    "signed_window_amount",
    "verb_from_amount",
]
