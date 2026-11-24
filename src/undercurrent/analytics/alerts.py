"""FORMULAS §A10 / §B11–§B12 — alert lifecycle, cooldown, explanations."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from undercurrent.analytics.book import CENSORED_PHASE, BookSide
from undercurrent.analytics.foreign_flow import (
    AGGRESSIVE_ACCUMULATION,
    AGGRESSIVE_DISTRIBUTION,
    CLASSIFICATION_TYPES,
    FLOW_SPIKE,
    STEALTH_ACCUMULATION,
    STEALTH_DISTRIBUTION,
)

Severity = Literal["INFO", "WARN", "HIGH"]
Direction = Literal["BUY", "SELL"]

LIQUIDITY_TRAP = "LIQUIDITY_TRAP"
TRAP_WORDING_VI = "dấu hiệu thanh khoản ảo"
ACADEMIC_DISCLAIMER_VI = "Công cụ phân tích học thuật, không phải khuyến nghị đầu tư."

_SEV_RANK = {"INFO": 0, "WARN": 1, "HIGH": 2}


def _start_window(explanation: AlertExplanation) -> AlertExplanation:
    """Seed window ΣΔNFV / minutes on alert insert/reopen."""
    bar = float(explanation.dnfv_vnd or 0.0)
    return explanation.model_copy(update={"window_dnfv_vnd": bar, "window_min": 1})


def _accumulate_window(
    prev: AlertExplanation | TrapExplanation, explanation: AlertExplanation
) -> AlertExplanation:
    """Add this bar's ΔNFV into the open alert window totals."""
    if not isinstance(prev, AlertExplanation):
        return _start_window(explanation)
    bar = float(explanation.dnfv_vnd or 0.0)
    w = float(prev.window_dnfv_vnd if prev.window_dnfv_vnd is not None else 0.0) + bar
    n = int(prev.window_min or 0) + 1
    return explanation.model_copy(update={"window_dnfv_vnd": w, "window_min": n})


class FuturesContext(BaseModel):
    symbol: str | None = None
    net_contracts: float | None = None
    net_vnd: float | None = None
    note: str = "context_only"


class AlertExplanation(BaseModel):
    """Module A — FORMULAS §A10 / F004 contracts."""

    dnfv_vnd: float | None
    z_a: float | None
    s_pos: float
    s_neg: float
    h: float
    r_run: float | None
    c_sigma_run: float | None
    stealth_c: float
    fshare_pct: float | None
    ru: float | None
    room_tight: bool
    baseline_n: int
    baseline_window: str
    data_time_hcm: str
    source: str = "NEO"
    quality_flags: list[str] = Field(default_factory=list)
    futures_context: FuturesContext = Field(default_factory=FuturesContext)
    warmup: list[str] = Field(default_factory=list)
    suppress_reason: str | None = None
    direction: Direction | None = None
    # Σ ΔNFV over the open alert window (FORMULAS §A10 UI amount)
    window_dnfv_vnd: float | None = None
    window_min: int | None = None


class TrapExplanation(BaseModel):
    """Module B LIQUIDITY_TRAP — specs/005-book-integrity/contracts/alert-explanation.md.

    FORMULAS §B11–§B12. Side casing BID/ASK. Wording never uses spoofing/thao túng.
    """

    side: str  # BID | ASK
    z_cr: float | None
    pull_count_5m: int
    pull_event_ids: list[int]
    thin_book_opposite: bool
    tau_lb: float | None
    tau_censor: str | None
    tau_pct90: float | None
    baseline_n: int
    baseline_window: str
    data_time_hcm: str
    source: str = "NEO"
    quality_flags: list[str] = Field(default_factory=list)
    warmup: list[str] = Field(default_factory=list)
    opposite_alert_id: int | None = None
    wording: str = TRAP_WORDING_VI
    disclaimer: str = ACADEMIC_DISCLAIMER_VI


@dataclass
class OpenAlert:
    """In-memory alert; mutated in place; flushed once at end of run."""

    alert_id: int
    alert_type: str
    ts: datetime
    severity: Severity
    explanation: AlertExplanation | TrapExplanation
    ended_at: datetime | None = None
    parent_alert_id: int | None = None
    direction: Direction | None = None
    side: str | None = None  # BID | ASK for Module B; NULL for Module A


@dataclass
class AlertEvent:
    """Test/observability signal — does NOT imply a DB insert."""

    action: Literal["insert", "reopen", "end", "escalate"]
    alert: OpenAlert


def assign_severity(
    alert_type: str,
    *,
    z_a_day: float | None,
    day_z_high: float,
    warmup: list[str] | None = None,
    class_direction: str | None = None,
) -> Severity:
    """FORMULAS §A10 severity."""
    wu = warmup or []
    if "WARMUP_SAME_SESSION" in wu or alert_type == FLOW_SPIKE:
        return "INFO"
    if alert_type not in CLASSIFICATION_TYPES:
        return "WARN"
    if z_a_day is None or abs(z_a_day) < day_z_high:
        return "WARN"
    if class_direction == "acc" and z_a_day >= day_z_high:
        return "HIGH"
    if class_direction == "dist" and z_a_day <= -day_z_high:
        return "HIGH"
    if class_direction is None:
        return "HIGH"
    return "WARN"


def assign_trap_severity(
    *,
    warmup: list[str] | None,
    thin_book_opposite: bool,
    tau_lb: float | None,
    tau_pct90: float | None,
    tau_censor: str | None,
) -> Severity:
    """FORMULAS §B11 / §B13 severity for LIQUIDITY_TRAP.

    Default WARN; WARMUP_SAME_SESSION → INFO; HIGH when opposite THIN_BOOK
    or τ_lb > pct90 (phase-censored τ_lb ≤ pct90 is unknown, not slow).
    """
    _ = tau_censor  # documented for callers; ≤ pct90 case never reaches HIGH branch
    wu = warmup or []
    if "WARMUP_SAME_SESSION" in wu:
        return "INFO"
    if thin_book_opposite:
        return "HIGH"
    if tau_lb is not None and tau_pct90 is not None and tau_lb > tau_pct90:
        # CENSORED_PHASE with τ_lb ≤ pct90 never enters here (unknown, not slow).
        if tau_censor == CENSORED_PHASE and tau_lb <= tau_pct90:
            return "WARN"
        return "HIGH"
    return "WARN"


def class_direction(cls: str) -> str | None:
    if cls in (STEALTH_ACCUMULATION, AGGRESSIVE_ACCUMULATION):
        return "acc"
    if cls in (STEALTH_DISTRIBUTION, AGGRESSIVE_DISTRIBUTION):
        return "dist"
    return None


def class_flow_direction(cls: str) -> Direction | None:
    """BUY for accumulation, SELL for distribution."""
    d = class_direction(cls)
    if d == "acc":
        return "BUY"
    if d == "dist":
        return "SELL"
    return None


def is_escalation(prev: str, new: str) -> bool:
    return (prev, new) in {
        (STEALTH_ACCUMULATION, AGGRESSIVE_ACCUMULATION),
        (STEALTH_DISTRIBUTION, AGGRESSIVE_DISTRIBUTION),
    }


@dataclass
class AlertLifecycle:
    """Per-symbol alert state — FORMULAS §A10.

    Alerts live as ``OpenAlert`` objects; DB insert happens once via ``export()``.
    """

    cooldown_min: float
    by_type: dict[str, OpenAlert] = field(default_factory=dict)
    all_alerts: list[OpenAlert] = field(default_factory=list)
    _next_id: int = 1

    def _alloc(self) -> int:
        i = self._next_id
        self._next_id += 1
        return i

    def _in_cooldown(self, last_ts: datetime, now: datetime) -> bool:
        return now < last_ts + timedelta(minutes=self.cooldown_min)

    def active_classification(self) -> OpenAlert | None:
        for t, a in self.by_type.items():
            if t in CLASSIFICATION_TYPES and a.ended_at is None:
                return a
        return None

    def export(self) -> list[OpenAlert]:
        """Unique alert objects created this session (one row each)."""
        return list(self.all_alerts)

    def on_bar_class(
        self,
        *,
        cls: str | None,
        ts: datetime,
        explanation: AlertExplanation,
        severity: Severity,
        block_alerts: bool = False,
    ) -> list[AlertEvent]:
        events: list[AlertEvent] = []
        if block_alerts:
            for t, a in list(self.by_type.items()):
                if t in CLASSIFICATION_TYPES and a.ended_at is None:
                    a.ended_at = ts
                    a.explanation = explanation.model_copy(
                        update={"suppress_reason": "INSUFFICIENT_BASELINE"}
                    )
                    events.append(AlertEvent("end", a))
            return events

        active = self.active_classification()
        class_cls = cls if cls in CLASSIFICATION_TYPES else None
        direction = class_flow_direction(class_cls) if class_cls else None
        if direction is not None:
            explanation = explanation.model_copy(update={"direction": direction})

        if (
            active is not None
            and class_cls is not None
            and is_escalation(active.alert_type, class_cls)
        ):
            active.ended_at = ts
            events.append(AlertEvent("end", active))
            child = OpenAlert(
                alert_id=self._alloc(),
                alert_type=class_cls,
                ts=ts,
                severity=severity,
                explanation=_start_window(explanation),
                parent_alert_id=active.alert_id,
                direction=direction,
            )
            self.by_type[class_cls] = child
            self.all_alerts.append(child)
            events.append(AlertEvent("escalate", child))
            return events

        if active is not None and class_cls == active.alert_type:
            # refresh explanation on the open object (same row); accumulate window ΔNFV
            active.explanation = _accumulate_window(active.explanation, explanation)
            active.severity = severity
            return events

        if active is not None and class_cls != active.alert_type:
            active.ended_at = ts
            events.append(AlertEvent("end", active))

        if class_cls is None:
            return events

        prev = self.by_type.get(class_cls)
        if (
            prev is not None
            and prev.ended_at is not None
            and self._in_cooldown(prev.ts, ts)
        ):
            prev.ended_at = None
            prev.explanation = _start_window(explanation)
            prev.severity = severity
            prev.direction = direction
            events.append(AlertEvent("reopen", prev))
            return events

        if prev is not None and self._in_cooldown(prev.ts, ts):
            return events

        alert = OpenAlert(
            alert_id=self._alloc(),
            alert_type=class_cls,
            ts=ts,
            severity=severity,
            explanation=_start_window(explanation),
            direction=direction,
        )
        self.by_type[class_cls] = alert
        self.all_alerts.append(alert)
        events.append(AlertEvent("insert", alert))
        return events

    def on_spike(
        self,
        *,
        ts: datetime,
        dnfv: float,
        explanation: AlertExplanation,
    ) -> list[AlertEvent]:
        if self.active_classification() is not None:
            return []
        prev = self.by_type.get(FLOW_SPIKE)
        if prev is not None and self._in_cooldown(prev.ts, ts):
            return []
        direction: Direction = "BUY" if dnfv > 0 else "SELL"
        exp = explanation.model_copy(update={"direction": direction, "dnfv_vnd": dnfv})
        alert = OpenAlert(
            alert_id=self._alloc(),
            alert_type=FLOW_SPIKE,
            ts=ts,
            severity="INFO",
            explanation=exp,
            ended_at=ts,
            direction=direction,
        )
        self.by_type[FLOW_SPIKE] = alert
        self.all_alerts.append(alert)
        return [AlertEvent("insert", alert)]


@dataclass
class TrapLifecycle:
    """Per-symbol Module B traps — FORMULAS §B12.

    Keyed by ``(LIQUIDITY_TRAP, side)`` with side BID|ASK.
    """

    cooldown_min: float
    by_side: dict[str, OpenAlert] = field(default_factory=dict)
    all_alerts: list[OpenAlert] = field(default_factory=list)
    _next_id: int = 1

    def _alloc(self) -> int:
        i = self._next_id
        self._next_id += 1
        return i

    def _side_key(self, side: str | BookSide) -> str:
        return side.value if isinstance(side, BookSide) else str(side)

    def _in_cooldown(self, last_ts: datetime, now: datetime) -> bool:
        return now < last_ts + timedelta(minutes=self.cooldown_min)

    def active(self, side: str | BookSide) -> OpenAlert | None:
        a = self.by_side.get(self._side_key(side))
        if a is not None and a.ended_at is None:
            return a
        return None

    def export(self) -> list[OpenAlert]:
        return list(self.all_alerts)

    def on_bar(
        self,
        *,
        side: str | BookSide,
        fire: bool,
        ts: datetime,
        explanation: TrapExplanation,
        severity: Severity,
    ) -> list[AlertEvent]:
        """Edge enter / clear / escalate / reopen — FORMULAS §B12."""
        sk = self._side_key(side)
        explanation = explanation.model_copy(update={"side": sk})
        events: list[AlertEvent] = []
        active = self.active(sk)

        if active is not None and not fire:
            active.ended_at = ts
            events.append(AlertEvent("end", active))
            return events

        if not fire:
            return events

        if active is not None:
            prev_rank = _SEV_RANK.get(active.severity, 0)
            new_rank = _SEV_RANK.get(severity, 0)
            if new_rank > prev_rank:
                active.ended_at = ts
                events.append(AlertEvent("end", active))
                child = OpenAlert(
                    alert_id=self._alloc(),
                    alert_type=LIQUIDITY_TRAP,
                    ts=ts,
                    severity=severity,
                    explanation=explanation,
                    parent_alert_id=active.alert_id,
                    side=sk,
                )
                self.by_side[sk] = child
                self.all_alerts.append(child)
                events.append(AlertEvent("escalate", child))
                return events
            active.explanation = explanation
            active.severity = severity
            return events

        prev = self.by_side.get(sk)
        if (
            prev is not None
            and prev.ended_at is not None
            and self._in_cooldown(prev.ts, ts)
        ):
            prev.ended_at = None
            prev.explanation = explanation
            prev.severity = severity
            events.append(AlertEvent("reopen", prev))
            return events

        if prev is not None and prev.ended_at is None:
            return events

        if prev is not None and self._in_cooldown(prev.ts, ts):
            return events

        alert = OpenAlert(
            alert_id=self._alloc(),
            alert_type=LIQUIDITY_TRAP,
            ts=ts,
            severity=severity,
            explanation=explanation,
            side=sk,
        )
        self.by_side[sk] = alert
        self.all_alerts.append(alert)
        events.append(AlertEvent("insert", alert))
        return events

    def end_phase(self, *, ts: datetime) -> list[AlertEvent]:
        """CONT phase end — FORMULAS §B12 ENDED_BY_PHASE."""
        events: list[AlertEvent] = []
        for _sk, a in list(self.by_side.items()):
            if a.ended_at is not None:
                continue
            a.ended_at = ts
            if isinstance(a.explanation, TrapExplanation):
                flags = list(a.explanation.quality_flags)
                if "ENDED_BY_PHASE" not in flags:
                    flags.append("ENDED_BY_PHASE")
                a.explanation = a.explanation.model_copy(update={"quality_flags": flags})
            events.append(AlertEvent("end", a))
        return events

    def cross_link_opposites(self) -> None:
        """Set opposite_alert_id when both BID and ASK traps are open."""
        bid = self.active("BID")
        ask = self.active("ASK")
        if bid is None or ask is None:
            return
        if isinstance(bid.explanation, TrapExplanation):
            bid.explanation = bid.explanation.model_copy(
                update={"opposite_alert_id": ask.alert_id}
            )
        if isinstance(ask.explanation, TrapExplanation):
            ask.explanation = ask.explanation.model_copy(
                update={"opposite_alert_id": bid.alert_id}
            )


def alert_to_row(
    alert: OpenAlert,
    *,
    symbol: str,
    session_date: Any,
    run_id: str,
    config_hash: str,
    module: str = "A",
) -> dict[str, Any]:
    exp = alert.explanation.model_dump()
    if alert.direction is not None:
        exp["direction"] = alert.direction
    return {
        "ts": alert.ts,
        "session_date": session_date,
        "symbol": symbol,
        "module": module,
        "alert_type": alert.alert_type,
        "severity": alert.severity,
        "explanation": exp,
        "run_id": run_id,
        "config_hash": config_hash,
        "ended_at": alert.ended_at,
        "side": alert.side,
        # memory-local ids; remapped to DB serials in replace_alerts_for_config
        "parent_alert_id": alert.parent_alert_id,
        "_local_id": alert.alert_id,
    }
