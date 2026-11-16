"""Ephemeral ingest state — pure fold over bronze (recv_ts, seq) order."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class DupStats:
    suppressed: int = 0
    total: int = 0

    @property
    def ratio(self) -> float:
        return (self.suppressed / self.total) if self.total else 0.0


@dataclass
class RegressStats:
    count: int = 0
    min_delta: int | None = None  # seen_max - frame_value
    max_delta: int | None = None
    samples: list[dict[str, Any]] = field(default_factory=list)  # first 20

    def note(self, *, bronze_file: str, seq: int, seen_max: int, frame_value: int) -> None:
        delta = seen_max - frame_value
        self.count += 1
        self.min_delta = delta if self.min_delta is None else min(self.min_delta, delta)
        self.max_delta = delta if self.max_delta is None else max(self.max_delta, delta)
        if len(self.samples) < 20:
            self.samples.append(
                {
                    "bronze_file": bronze_file,
                    "seq": seq,
                    "seen_max": seen_max,
                    "frame_value": frame_value,
                }
            )


@dataclass
class IngestState:
    max_cum_vol: dict[str, int] = field(default_factory=dict)
    last_payload_hash: dict[str, bytes] = field(default_factory=dict)
    dup_stats: dict[str, DupStats] = field(default_factory=dict)
    regress_stats: dict[str, RegressStats] = field(default_factory=dict)
    market_session: dict[str, str] = field(default_factory=dict)  # market → phase
    market_session_ts: dict[str, datetime] = field(default_factory=dict)
    last_auction_leave_ts: dict[str, datetime] = field(default_factory=dict)
    # market → (opened_at, from_status)
    phase_mismatch_open: dict[str, tuple[datetime, str]] = field(default_factory=dict)
    # (session_date, market) → transition dicts for PHASE_MISMATCH aggregate
    phase_mismatch_transitions: dict[tuple[Any, str], list[dict[str, Any]]] = field(
        default_factory=dict
    )
    oi_by_symbol: dict[str, tuple[datetime, int]] = field(default_factory=dict)
    unsupported_topics: dict[str, int] = field(default_factory=dict)
    frames_seen: int = 0
    silver_written: int = 0
    malformed_decode: int = 0
    stale_regress: int = 0
    suppressed_identical: int = 0
    oi_non_null: int = 0
    last_malformed: dict[str, Any] | None = None
    exchange_latencies_ms: list[float] = field(default_factory=list)
    peak_rss_mb: float | None = None

    def note_frame(self) -> None:
        self.frames_seen += 1

    def note_unsupported(self, topic: str) -> None:
        self.unsupported_topics[topic] = self.unsupported_topics.get(topic, 0) + 1

    def asof_oi(self, symbol: str, asof: datetime) -> int | None:
        row = self.oi_by_symbol.get(symbol)
        if row is None:
            return None
        ts, oi = row
        return oi if ts <= asof else None

    def set_oi(self, symbol: str, ts: datetime, oi: int) -> None:
        prev = self.oi_by_symbol.get(symbol)
        if prev is None or ts >= prev[0]:
            self.oi_by_symbol[symbol] = (ts, oi)

    def dump_coverage(self) -> dict[str, Any]:
        return {
            "frames_seen": self.frames_seen,
            "silver_written": self.silver_written,
            "malformed_decode": self.malformed_decode,
            "stale_regress": self.stale_regress,
            "suppressed_identical": self.suppressed_identical,
            "oi_non_null": self.oi_non_null,
            "unsupported_topics": dict(self.unsupported_topics),
            "peak_rss_mb": self.peak_rss_mb,
        }
