"""DQ checks — check(event, state) -> list[Issue]."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.common.clock import session_date_of
from undercurrent.dq.state import DupStats, IngestState, RegressStats
from undercurrent.dq.types import Issue
from undercurrent.market_rules import is_auction_phase, is_continuous_phase, session_phase_at

AUCTION_GRACE = timedelta(seconds=10)
PHASE_MISMATCH_AFTER = timedelta(seconds=60)
HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def check_stale_regress(
    *,
    symbol: str,
    session_date: Any,
    cum_vol: int | None,
    bronze_file: str,
    seq: int,
    state: IngestState,
    data_ts: datetime | None = None,
) -> bool:
    """Return True if frame must be excluded from silver (regress). Aggregates stats."""
    del session_date, data_ts  # reserved for callers / finalize
    if cum_vol is None:
        return False
    prev = state.max_cum_vol.get(symbol)
    if prev is not None and cum_vol < prev:
        state.stale_regress += 1
        stats = state.regress_stats.setdefault(symbol, RegressStats())
        stats.note(bronze_file=bronze_file, seq=seq, seen_max=prev, frame_value=cum_vol)
        return True
    state.max_cum_vol[symbol] = cum_vol if prev is None else max(prev, cum_vol)
    return False


def _dq_config() -> dict[str, Any]:
    """Load ``configs/dq.yaml`` (not hashed into engine config_hash)."""
    try:
        from pathlib import Path

        import yaml

        from undercurrent.common.settings import get_settings

        root = Path(get_settings().analytics_config).resolve().parent
        path = root / "dq.yaml"
        if not path.is_file():
            return {}
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return raw if isinstance(raw, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _stale_regress_warn_share() -> float:
    """``dq.stale_regress_warn_share`` (default 0.10)."""
    return float(_dq_config().get("stale_regress_warn_share", 0.10))


def stale_regress_severity(
    *,
    count: int,
    frames_total: int,
    warn_share: float,
    overlaps_feed_gap: bool,
) -> str:
    """INFO normally; WARN when share > threshold or overlaps FEED_GAP."""
    if overlaps_feed_gap:
        return "WARN"
    if frames_total > 0 and (count / frames_total) > warn_share:
        return "WARN"
    return "INFO"


def finalize_stale_regress_issues(
    state: IngestState,
    *,
    session_date: Any,
    warn_share: float | None = None,
    feed_gap_symbols: set[str] | frozenset[str] | None = None,
) -> list[Issue]:
    """One STALE_REGRESS issue per symbol. Severity INFO unless share/FEED_GAP."""
    thr = _stale_regress_warn_share() if warn_share is None else float(warn_share)
    gap_syms = {s.upper() for s in (feed_gap_symbols or ())}
    out: list[Issue] = []
    for symbol, stats in state.regress_stats.items():
        if stats.count <= 0:
            continue
        dup = state.dup_stats.get(symbol)
        frames_total = int(dup.total) if dup is not None and dup.total > 0 else 0
        # Denominator: stockInfo frames seen for the symbol (dup counter includes regress).
        share = (stats.count / frames_total) if frames_total > 0 else 0.0
        overlaps = symbol.upper() in gap_syms
        sev = stale_regress_severity(
            count=stats.count,
            frames_total=frames_total,
            warn_share=thr,
            overlaps_feed_gap=overlaps,
        )
        out.append(
            Issue(
                issue_type="STALE_REGRESS",
                severity=sev,  # type: ignore[arg-type]
                symbol=symbol,
                session_date=session_date,
                details={
                    "count": stats.count,
                    "frames_total": frames_total,
                    "share": round(share, 6),
                    "warn_share": thr,
                    "overlaps_feed_gap": overlaps,
                    "min_delta": stats.min_delta,
                    "max_delta": stats.max_delta,
                    "samples": list(stats.samples),
                },
            )
        )
    return out


def check_duplicate_payload(
    *,
    symbol: str,
    payload_hash: bytes,
    state: IngestState,
    phase: str | None = None,
) -> bool:
    """Return True if this frame should be suppressed (byte-identical consecutive)."""
    del phase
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


def finalize_unsupported_topic_issues(
    state: IngestState,
    *,
    session_date: Any,
) -> list[Issue]:
    total = sum(state.unsupported_topics.values())
    if total <= 0:
        return []
    return [
        Issue(
            issue_type="UNSUPPORTED_TOPIC",
            severity="INFO",
            session_date=session_date,
            details={"count": total, "by_topic": dict(state.unsupported_topics)},
        )
    ]


def finalize_malformed_issues(
    state: IngestState,
    *,
    session_date: Any,
) -> list[Issue]:
    if state.malformed_decode <= 0:
        return []
    details: dict[str, Any] = {"count": state.malformed_decode}
    if state.last_malformed:
        details["sample"] = dict(state.last_malformed)
    return [
        Issue(
            issue_type="MALFORMED",
            severity="ERROR",
            session_date=session_date,
            provider="NEO",
            details=details,
        )
    ]


def finalize_pipeline_stats_issue(
    state: IngestState,
    *,
    session_date: Any,
) -> list[Issue]:
    """Session coverage for DQ report (frames_seen from one run, upserted)."""
    return [
        Issue(
            issue_type="PIPELINE_STATS",
            severity="INFO",
            session_date=session_date,
            source="aggregate",
            details={
                "frames_seen": state.frames_seen,
                "silver_written": state.silver_written,
                "malformed_decode": state.malformed_decode,
                "stale_regress": state.stale_regress,
                "suppressed_identical": state.suppressed_identical,
            },
        )
    ]


def update_market_session(
    *,
    market: str,
    status: str,
    ts: datetime,
    state: IngestState,
) -> list[Issue]:
    """Update as-of phase; record PHASE_MISMATCH transitions (finalized at end)."""
    m = market.upper()
    mkey = "FU" if m == "FU" else m
    prev = state.market_session.get(mkey)
    neo_phase = _neo_status_to_phase(status)
    if prev is not None and is_auction_phase(prev) and not is_auction_phase(neo_phase):
        state.last_auction_leave_ts[mkey] = ts
    state.market_session[mkey] = neo_phase
    state.market_session_ts[mkey] = ts

    clock = session_phase_at("HOSE" if mkey == "HOSE" else ("FU" if mkey == "FU" else mkey), ts)
    if clock and neo_phase and clock != neo_phase and not _compatible(clock, neo_phase):
        opened = state.phase_mismatch_open.get(mkey)
        if opened is None:
            state.phase_mismatch_open[mkey] = (ts, neo_phase)
        else:
            opened_at, from_status = opened
            if ts - opened_at >= PHASE_MISMATCH_AFTER:
                sd = session_date_of(ts)
                transition = {
                    "from_status": from_status,
                    "to_status": neo_phase,
                    "clock_phase": clock,
                    "lag_s": (ts - opened_at).total_seconds(),
                    "at": ts.astimezone(HCM).isoformat(),
                }
                key = (sd, mkey)
                state.phase_mismatch_transitions.setdefault(key, []).append(transition)
                state.phase_mismatch_open.pop(mkey, None)
    else:
        state.phase_mismatch_open.pop(mkey, None)
    return []


def finalize_phase_mismatch_issues(state: IngestState) -> list[Issue]:
    """One PHASE_MISMATCH per (session_date, market) with all transitions."""
    out: list[Issue] = []
    for (sd, market), transitions in sorted(
        state.phase_mismatch_transitions.items(),
        key=lambda kv: (str(kv[0][0]), kv[0][1]),
    ):
        if not transitions:
            continue
        last_at = transitions[-1].get("at")
        data_ts: datetime | None = None
        if isinstance(last_at, str):
            try:
                data_ts = datetime.fromisoformat(last_at)
            except ValueError:
                data_ts = None
        out.append(
            Issue(
                issue_type="PHASE_MISMATCH",
                severity="INFO",
                session_date=sd,
                symbol=market,
                provider="NEO",
                data_ts=data_ts,
                source="aggregate",
                details={"transitions": list(transitions)},
            )
        )
    return out


def _compatible(clock: str, neo: str) -> bool:
    if clock == neo:
        return True
    if neo in {"LO", "CONT", "CONT_AM", "CONT_PM"} and clock in {"CONT_AM", "CONT_PM", "LO"}:
        return True
    return False


def _neo_status_to_phase(status: str) -> str:
    s = status.upper()
    if s in {"ATO", "ATC", "BREAK", "CLOSED", "PT", "PLO"}:
        return s
    if s in {"LO", "CONT"}:
        return "CONT_AM"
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
