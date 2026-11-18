"""FORMULAS §S4 accuracy buckets."""

import random

from undercurrent.execution.batch_eval import (
    SampleOrder,
    accuracy_table,
    log_uniform_notional,
    notional_bucket_bn,
    participation_bucket,
    refused_share_pct,
    table_hash,
)


def test_log_uniform_and_buckets() -> None:
    rng = random.Random(42)
    xs = [log_uniform_notional(rng) for _ in range(100)]
    assert min(xs) >= 5e8 - 1
    assert max(xs) <= 2e10 + 1
    assert participation_bucket(0.0) == "[0,1%)"
    assert participation_bucket(0.12) == "[10,25%)"
    assert notional_bucket_bn(15e9) == "[10,20]"


def test_refused_share_pct() -> None:
    # 100 fill + 30 pull + 70 cancel → pull 15%, cancel 35%
    assert refused_share_pct(
        refused_qty=30,
        filled_qty=100,
        refused_at_pull_qty=30,
        refused_cancel_qty=70,
    ) == 15.0
    assert refused_share_pct(
        refused_qty=70,
        filled_qty=100,
        refused_at_pull_qty=30,
        refused_cancel_qty=70,
    ) == 35.0
    assert (
        refused_share_pct(
            refused_qty=0,
            filled_qty=0,
            refused_at_pull_qty=0,
            refused_cancel_qty=0,
        )
        == 0.0
    )


def test_accuracy_table_hash_stable() -> None:
    samples = [
        SampleOrder(
            notional_vnd=1e9,
            participation=0.02,
            gate_overall="PASS",
            is_bps=10.0,
            i_lo=8.0,
            i_hi=12.0,
            filled_qty=100,
            refused_at_pull_qty=30,
            refused_cancel_qty=70,
            refused_at_pull_share_pct=15.0,
            refused_cancel_share_pct=35.0,
        ),
        SampleOrder(
            notional_vnd=12e9,
            participation=0.3,
            gate_overall="REJECT",
            is_bps=5.0,
            i_lo=16.0,
            i_hi=30.0,
            filled_qty=50,
            refused_at_pull_qty=50,
            refused_cancel_qty=0,
            refused_at_pull_share_pct=50.0,
            refused_cancel_share_pct=0.0,
        ),
    ]
    a = accuracy_table(samples, by="participation")
    b = accuracy_table(samples, by="participation")
    assert table_hash(a) == table_hash(b)
    cell = next(r for r in a if r.bucket == "[1,5%)" and r.gate_overall == "PASS")
    assert cell.n == 1
    assert cell.insufficient is True
    assert cell.mean_refused_at_pull_share_pct == 15.0
    assert cell.p90_refused_at_pull_share_pct == 15.0
    assert cell.mean_refused_cancel_share_pct == 35.0
    assert cell.p90_refused_cancel_share_pct == 35.0


def test_bucket_p90_refused_share() -> None:
    # Ten orders in [1,5%) ALL with cancel shares 0,10,...,90 → p90 = 81
    samples = [
        SampleOrder(
            notional_vnd=1e9,
            participation=0.02,
            gate_overall="PASS",
            is_bps=10.0,
            i_lo=8.0,
            i_hi=12.0,
            refused_at_pull_share_pct=0.0,
            refused_cancel_share_pct=float(i * 10),
        )
        for i in range(10)
    ]
    rows = accuracy_table(samples, by="participation")
    cell = next(r for r in rows if r.bucket == "[1,5%)" and r.gate_overall == "ALL")
    assert cell.n == 10
    assert cell.mean_refused_cancel_share_pct == 45.0
    assert cell.p90_refused_cancel_share_pct == 81.0
