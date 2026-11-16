"""FORMULAS §A10 — alert lifecycle, cooldown, AlertExplanation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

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


class FuturesContext(BaseModel):
    symbol: str | None = None
    net_contracts: float | None = None
    net_vnd: float | None = None
    note: str = "context_only"


class AlertExplanation(BaseModel):
    """contracts/alert-explanation.md — FORMULAS §A10."""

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


@dataclass
class OpenAlert:
    """In-memory alert; mutated in place; flushed once at end of run."""

    alert_id: int
    alert_type: str
    ts: datetime
    severity: Severity
    explanation: AlertExplanation
    ended_at: datetime | None = None
    parent_alert_id: int | None = None
    direction: Direction | None = None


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
                explanation=explanation,
                parent_alert_id=active.alert_id,
                direction=direction,
            )
            self.by_type[class_cls] = child
            self.all_alerts.append(child)
            events.append(AlertEvent("escalate", child))
            return events

        if active is not None and class_cls == active.alert_type:
            # refresh explanation on the open object (same row)
            active.explanation = explanation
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
            prev.explanation = explanation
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
            explanation=explanation,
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


def alert_to_row(
    alert: OpenAlert,
    *,
    symbol: str,
    session_date: Any,
    run_id: str,
    config_hash: str,
) -> dict[str, Any]:
    exp = alert.explanation.model_dump()
    if alert.direction is not None:
        exp["direction"] = alert.direction
    return {
        "ts": alert.ts,
        "session_date": session_date,
        "symbol": symbol,
        "module": "A",
        "alert_type": alert.alert_type,
        "severity": alert.severity,
        "explanation": exp,
        "run_id": run_id,
        "config_hash": config_hash,
        "ended_at": alert.ended_at,
        # memory-local ids; remapped to DB serials in replace_alerts_for_config
        "parent_alert_id": alert.parent_alert_id,
        "_local_id": alert.alert_id,
    }
