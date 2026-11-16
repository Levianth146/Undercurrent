"""No look-ahead: truncating future snapshots must not change metrics at t."""

from __future__ import annotations

from undercurrent.analytics.book import (
    BookLevel,
    BookSide,
    BookSnapshot,
    attribute_exec,
    cancellations_per_level,
    ofi_l1_l3,
    removed_depth_per_level,
)


def _snap(b1: float, a1: float, qb: int, qa: int) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(b1, qb), BookLevel(b1 - 1.0, qb), BookLevel(b1 - 2.0, qb)],
        ask=[BookLevel(a1, qa), BookLevel(a1 + 1.0, qa), BookLevel(a1 + 2.0, qa)],
    )


def _interval_metrics(
    snaps: list[BookSnapshot],
) -> list[tuple[int, dict[float, int], dict[float, int]]]:
    """Per consecutive pair: (ofi, cancel_bid, cancel_ask)."""
    out: list[tuple[int, dict[float, int], dict[float, int]]] = []
    for i in range(1, len(snaps)):
        prev, cur = snaps[i - 1], snaps[i]
        ofi = ofi_l1_l3(prev, cur)
        # synthetic trade: consume min(5, ask L1) on ask if mid rose
        dvol = 5
        last = cur.ask[0].price
        prev_last = prev.ask[0].price
        attr = attribute_exec(
            prev=prev,
            delta_vol=dvol,
            delta_val=last * dvol,
            last_px=last,
            prev_last=prev_last,
            exchange="HNX",
        )
        rem_b = removed_depth_per_level(prev, cur, side=BookSide.BID)
        rem_a = removed_depth_per_level(prev, cur, side=BookSide.ASK)
        cb = cancellations_per_level(rem_b, attr.exec_bid, ambiguous=attr.ambiguous)
        ca = cancellations_per_level(rem_a, attr.exec_ask, ambiguous=attr.ambiguous)
        out.append((ofi, cb, ca))
    return out


def test_truncate_after_t_unchanged() -> None:
    # 6 snapshots; metrics through index 3 must match prefix of full run
    snaps = [_snap(100.0, 101.0, 10 + i, 12 + i) for i in range(6)]
    full = _interval_metrics(snaps)
    trunc = _interval_metrics(snaps[:4])  # intervals among first 4 snaps → 3 intervals
    assert trunc == full[: len(trunc)]
