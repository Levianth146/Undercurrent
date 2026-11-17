"""Batch sampler determinism."""

import random

from undercurrent.execution.batch_eval import log_uniform_notional


def test_seed_reproducible() -> None:
    a = [log_uniform_notional(random.Random(7)) for _ in range(20)]
    b = [log_uniform_notional(random.Random(7)) for _ in range(20)]
    assert a == b
