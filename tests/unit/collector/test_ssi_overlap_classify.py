from __future__ import annotations

from datetime import date

from undercurrent.collector.ssi_report import classify_overlap


def test_identical_and_correction() -> None:
    d = date(2026, 1, 2)
    prior = {("AAA", d): {"close_price": 100, "total_match": 10}}
    same = {("AAA", d): {"close_price": 100, "total_match": 10}}
    changed = {("AAA", d): {"close_price": 101, "total_match": 10}}
    idents = classify_overlap(prior, same)
    assert idents[0].status == "IDENTICAL"
    corr = classify_overlap(prior, changed)
    assert corr[0].status == "CORRECTION"
    assert any(c.field == "close_price" for c in corr[0].changes)
