"""Per-call latency DoD: <50 ms excluding one-time setup (pure pretrade path)."""

from __future__ import annotations

import time
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.impact import BookLevel, build_ev_profile
from undercurrent.execution.pretrade import (
    BookSnapshot,
    IntegrityContext,
    default_paths,
    load_fees,
    load_limits,
    pretrade,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
# Representative VN30 equities (30 names) for batch timing
SYMBOLS = [
    "ACB", "BCM", "BID", "BVH", "CTG", "FPT", "GAS", "GVR", "HDB", "HPG",
    "MBB", "MSN", "MWG", "PLX", "SAB", "SHB", "SSB", "SSI", "STB", "TCB",
    "TPB", "VCB", "VHM", "VIB", "VIC", "VJC", "VNM", "VPB", "VRE", "VSH",
]


def test_batch_pretrade_per_call_under_50ms() -> None:
    lp, fp, _ = default_paths()
    limits, fees = load_limits(lp), load_fees(fp)  # setup — excluded
    ts = datetime(2026, 11, 16, 13, 0, tzinfo=HCM)
    book = BookSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        phase="CONT_PM",
        bids=(BookLevel(Decimal("100000"), 1000),),
        asks=(
            BookLevel(Decimal("100100"), 500),
            BookLevel(Decimal("100200"), 500),
            BookLevel(Decimal("100300"), 500),
        ),
        ceil_px=Decimal("110000"),
        floor_px=Decimal("90000"),
    )
    ev = build_ev_profile(
        prior_session_slot_vols={i: [1e5] for i in range(50)},
        n_prior_sessions=5,
        adv20_shares=1e7,
    )
    times: list[float] = []
    for sym in SYMBOLS:
        t0 = time.perf_counter()
        pretrade(
            symbol=sym,
            side="BUY",
            notional_vnd=Decimal("10000000000"),
            as_of=ts,
            book=book,
            adv20_vnd=Decimal("1e12"),
            sigma_d=0.02,
            ev=ev,
            integrity=IntegrityContext(available=True),
            portfolio=None,
            limits=limits,
            fees=fees,
            universe=SYMBOLS,
        )
        times.append((time.perf_counter() - t0) * 1000)
    assert len(times) == 30
    assert max(times) < 50.0, f"max per-call ms={max(times):.2f} times={times}"
