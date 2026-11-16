"""DQ checks — check(event, state) -> list[Issue]."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from undercurrent.dq.state import DupStats, IngestState
from undercurrent.dq.types import Issue
from undercurrent.market_rules import is_auction_phase, is_continuous_phase, session_phase_at

AUCTION_GRACE = timedelta(seconds=10)
PHASE_MISMATCH_AFTER = timedelta(seconds=60)


def check_stale_regress(
    *,
    symbol: str,
    session_date: Any,
    cum_vol: int | None,
    bronze_file: str,
    seq: int,
    state: IngestState,
    data_ts: datetime | None = None,
) -> list[Issue]:
    if cum_vol is None:
        return []
    prev = state.max_cum_vol.get(symbol)
    if prev is not None and cum_vol < prev:
        state.stale_regress += 1
        return [
            Issue(
                issue_type="STALE_REGRESS",
                severity="WARN",
                symbol=symbol,
                session_date=session_date,
                data_ts=data_ts,
                details={
                    "bronze_file": bronze_file,
                    "seq": seq,
                    "seen_max": prev,
                    "frame_value": cum_vol,
                },
            )
        ]
    state.max_cum_vol[symbol] = cum_vol if prev is None else max(prev, cum_vol)
    return []


def check_duplicate_payload(
    *,
    symbol: str,
    payload_hash: bytes,
    state: IngestState,
    phase: str | None = None,
) -> bool:
    """Return True if this frame should be suppressed (byte-identical consecutive)."""
    stats = state.dup_stats.setdefault(symbol, DupStats())
    stats.total += 1
    last = state.last_payload_hash.get(symbol)
    if last is not None and last == payload_hash:
        stats.suppressed += 1
        state.suppressed_identical += 1
        return True
    state.last_payload_hash[symbol] = payload_hash
    return False


def finalize_duplicate_issues(
    state: IngestState,
    *,
    session_date: Any,
    phase_hint: str | None = "CONT_AM",
) -> list[Issue]:
    out: list[Issue] = []
    for symbol, stats in state.dup_stats.items():
        if stats.suppressed <= 0:
            continue
        sev: Any = "INFO"
        if stats.ratio > 0.95 and is_continuous_phase(phase_hint):
            sev = "WARN"
        out.append(
            Issue(
                issue_type="DUPLICATE_SUPPRESSED",
                severity=sev,
                symbol=symbol,
                session_date=session_date,
                details={
                    "suppressed": stats.suppressed,
                    "total": stats.total,
                    "ratio": round(stats.ratio, 6),
                },
            )
        )
    return out


def update_market_session(
    *,
    market: str,
    status: str,
    ts: datetime,
    state: IngestState,
) -> list[Issue]:
    """Update as-of phase; emit PHASE_MISMATCH if clock disagrees > 60s."""
    issues: list[Issue] = []
    m = market.upper()
    if m == "FU":
        mkey = "FU"
    else:
        mkey = m
    prev = state.market_session.get(mkey)
    # Map LO → CONT-ish for auction leave detection
    neo_phase = _neo_status_to_phase(status)
    if prev is not None and is_auction_phase(prev) and not is_auction_phase(neo_phase):
        state.last_auction_leave_ts[mkey] = ts
    state.market_session[mkey] = neo_phase
    state.market_session_ts[mkey] = ts

    clock = session_phase_at("HOSE" if mkey == "HOSE" else ("FU" if mkey == "FU" else mkey), ts)
    if clock and neo_phase and clock != neo_phase and not _compatible(clock, neo_phase):
        opened = state.phase_mismatch_open.get(mkey)
        if opened is None:
            state.phase_mismatch_open[mkey] = ts
        elif ts - opened >= PHASE_MISMATCH_AFTER:
            issues.append(
                Issue(
                    issue_type="PHASE_MISMATCH",
                    severity="INFO",
                    data_ts=ts,
                    details={"market": mkey, "neo": neo_phase, "clock": clock},
                )
            )
            state.phase_mismatch_open.pop(mkey, None)
    else:
        state.phase_mismatch_open.pop(mkey, None)
    return issues


def _compatible(clock: str, neo: str) -> bool:
    if clock == neo:
        return True
    # NEO often uses LO for continuous
    if neo in {"LO", "CONT", "CONT_AM", "CONT_PM"} and clock in {"CONT_AM", "CONT_PM", "LO"}:
        return True
    return False


def _neo_status_to_phase(status: str) -> str:
    s = status.upper()
    if s in {"ATO", "ATC", "BREAK", "CLOSED", "PT", "PLO"}:
        return s
    if s in {"LO", "CONT"}:
        return "CONT_AM"  # refined by clock if needed
    return s


def effective_phase(
    *,
    market: str,
    ts: datetime,
    state: IngestState,
) -> str:
    mkey = market.upper()
    if mkey in state.market_session:
        return state.market_session[mkey]
    clock = session_phase_at(mkey if mkey != "FU" else "FU", ts)
    return clock or "CLOSED"


def auction_string_issue(
    *,
    field: str,
    phase: str,
    ts: datetime,
    market: str,
    state: IngestState,
    symbol: str,
    session_date: Any,
) -> Issue | None:
    """ATO/ATC string outside auction: grace → AUCTION_CARRYOVER else MALFORMED_FIELD."""
    if is_auction_phase(phase):
        return None
    leave = state.last_auction_leave_ts.get(market.upper())
    if leave is not None and ts - leave <= AUCTION_GRACE:
        return Issue(
            issue_type="AUCTION_CARRYOVER",
            severity="INFO",
            symbol=symbol,
            session_date=session_date,
            data_ts=ts,
            details={"field": field},
        )
    return Issue(
        issue_type="MALFORMED_FIELD",
        severity="WARN",
        symbol=symbol,
        session_date=session_date,
        data_ts=ts,
        details={"field": field},
    )
