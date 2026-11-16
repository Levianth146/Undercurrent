"""FORMULAS §A10 — alert lifecycle, cooldown, AlertExplanation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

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
    direction: Literal["BUY", "SELL"] | None = None


@dataclass
class OpenAlert:
    alert_id: int
    alert_type: str
    ts: datetime
    severity: Severity
    ended_at: datetime | None = None
    parent_alert_id: int | None = None


@dataclass
class AlertEvent:
    action: Literal["insert", "reopen", "end", "escalate"]
    alert_type: str
    ts: datetime
    severity: Severity
    ended_at: datetime | None
    parent_alert_id: int | None
    explanation: AlertExplanation
    alert_id: int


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


def is_escalation(prev: str, new: str) -> bool:
    return (prev, new) in {
        (STEALTH_ACCUMULATION, AGGRESSIVE_ACCUMULATION),
        (STEALTH_DISTRIBUTION, AGGRESSIVE_DISTRIBUTION),
    }


@dataclass
class AlertLifecycle:
    """Per-symbol alert state — FORMULAS §A10."""

    cooldown_min: float
    by_type: dict[str, OpenAlert] = field(default_factory=dict)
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

    def on_bar_class(
        self,
        *,
        cls: str | None,
        ts: datetime,
        explanation: AlertExplanation,
        severity: Severity,
        block_alerts: bool = False,
    ) -> list[AlertEvent]:
        """Process classification for one bar. ``cls`` may be None or a §A6 class (not spike)."""
        events: list[AlertEvent] = []
        if block_alerts:
            for t, a in list(self.by_type.items()):
                if t in CLASSIFICATION_TYPES and a.ended_at is None:
                    a.ended_at = ts
                    events.append(
                        AlertEvent(
                            "end",
                            t,
                            a.ts,
                            a.severity,
                            ts,
                            a.parent_alert_id,
                            explanation.model_copy(
                                update={"suppress_reason": "INSUFFICIENT_BASELINE"}
                            ),
                            a.alert_id,
                        )
                    )
            return events

        active = self.active_classification()
        class_cls = cls if cls in CLASSIFICATION_TYPES else None

        # Escalation
        if (
            active is not None
            and class_cls is not None
            and is_escalation(active.alert_type, class_cls)
        ):
            active.ended_at = ts
            events.append(
                AlertEvent(
                    "end",
                    active.alert_type,
                    active.ts,
                    active.severity,
                    ts,
                    active.parent_alert_id,
                    explanation,
                    active.alert_id,
                )
            )
            aid = self._alloc()
            child = OpenAlert(
                alert_id=aid,
                alert_type=class_cls,
                ts=ts,
                severity=severity,
                parent_alert_id=active.alert_id,
            )
            self.by_type[class_cls] = child
            events.append(
                AlertEvent(
                    "escalate",
                    class_cls,
                    ts,
                    severity,
                    None,
                    active.alert_id,
                    explanation,
                    aid,
                )
            )
            return events

        # Still same open class
        if active is not None and class_cls == active.alert_type:
            return events

        # Class cleared
        if active is not None and class_cls != active.alert_type:
            active.ended_at = ts
            events.append(
                AlertEvent(
                    "end",
                    active.alert_type,
                    active.ts,
                    active.severity,
                    ts,
                    active.parent_alert_id,
                    explanation,
                    active.alert_id,
                )
            )

        if class_cls is None:
            return events

        prev = self.by_type.get(class_cls)
        # Reopen within cooldown
        if (
            prev is not None
            and prev.ended_at is not None
            and self._in_cooldown(prev.ts, ts)
        ):
            prev.ended_at = None
            events.append(
                AlertEvent(
                    "reopen",
                    class_cls,
                    prev.ts,
                    prev.severity,
                    None,
                    prev.parent_alert_id,
                    explanation,
                    prev.alert_id,
                )
            )
            return events

        # Cooldown blocks new insert
        if prev is not None and self._in_cooldown(prev.ts, ts):
            return events

        aid = self._alloc()
        self.by_type[class_cls] = OpenAlert(
            alert_id=aid,
            alert_type=class_cls,
            ts=ts,
            severity=severity,
        )
        events.append(
            AlertEvent(
                "insert",
                class_cls,
                ts,
                severity,
                None,
                None,
                explanation,
                aid,
            )
        )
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
        direction: Literal["BUY", "SELL"] = "BUY" if dnfv > 0 else "SELL"
        exp = explanation.model_copy(update={"direction": direction, "dnfv_vnd": dnfv})
        aid = self._alloc()
        self.by_type[FLOW_SPIKE] = OpenAlert(
            alert_id=aid,
            alert_type=FLOW_SPIKE,
            ts=ts,
            severity="INFO",
            ended_at=ts,
        )
        return [
            AlertEvent(
                "insert",
                FLOW_SPIKE,
                ts,
                "INFO",
                ts,
                None,
                exp,
                aid,
            )
        ]
