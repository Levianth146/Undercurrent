"""FORMULAS §A10 / §B11–§B12 — alert lifecycle, cooldown, explanations."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from undercurrent.analytics.book import CENSORED_PHASE, BookSide
from undercurrent.analytics.foreign_flow import (
    ACCUMULATION,
    AGGRESSIVE_ACCUMULATION,
    AGGRESSIVE_DISTRIBUTION,
    CLASSIFICATION_TYPES,
    DISTRIBUTION,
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
    """Seed window ΣΔNFV / minutes on alert insert/reopen.

    Prefer engine-provided CUSUM-run ΣΔNFV (``window_dnfv_vnd``) over this bar's
    ΔNFV — amount sentence uses run start → alert bar (FORMULAS §A6).
    """
    n = int(explanation.window_min or explanation.n_bars or 1)
    w = (
        float(explanation.window_dnfv_vnd)
        if explanation.window_dnfv_vnd is not None
        else float(explanation.dnfv_vnd or 0.0)
    )
    return explanation.model_copy(
        update={"window_dnfv_vnd": w, "window_min": max(n, 1), "n_bars": max(n, 1)}
    )


def _accumulate_window(
    prev: AlertExplanation | TrapExplanation, explanation: AlertExplanation
) -> AlertExplanation:
    """Refresh window to current CUSUM-run ΣΔNFV / run length when provided."""
    if not isinstance(prev, AlertExplanation):
        return _start_window(explanation)
    run_n = explanation.window_min or explanation.n_bars
    if explanation.window_dnfv_vnd is not None and run_n is not None:
        n = max(int(run_n), 1)
        return explanation.model_copy(
            update={
                "window_dnfv_vnd": float(explanation.window_dnfv_vnd),
                "window_min": n,
                "n_bars": n,
            }
        )
    bar = float(explanation.dnfv_vnd or 0.0)
    w = float(prev.window_dnfv_vnd if prev.window_dnfv_vnd is not None else 0.0) + bar
    if run_n is not None:
        n = int(run_n)
    else:
        n = int(prev.window_min or 0) + 1
    return explanation.model_copy(
        update={"window_dnfv_vnd": w, "window_min": n, "n_bars": n}
    )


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
    # Minutes from CUSUM run start → this bar (FORMULAS §A6 UI window)
    window_min: int | None = None
    n_bars: int | None = None
    # Price moves against the dominant flow (§A6 ABSORPTION)
    absorption: bool = False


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
    # Generic ACCUMULATION/DISTRIBUTION are INFO by default (§A6 r19a10)
    if alert_type in (ACCUMULATION, DISTRIBUTION):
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
    if cls in (STEALTH_ACCUMULATION, AGGRESSIVE_ACCUMULATION, ACCUMULATION):
        return "acc"
    if cls in (STEALTH_DISTRIBUTION, AGGRESSIVE_DISTRIBUTION, DISTRIBUTION):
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
        (ACCUMULATION, STEALTH_ACCUMULATION),
        (ACCUMULATION, AGGRESSIVE_ACCUMULATION),
        (DISTRIBUTION, STEALTH_DISTRIBUTION),
        (DISTRIBUTION, AGGRESSIVE_DISTRIBUTION),
    }


@dataclass
class AlertLifecycle:
    """Per-symbol alert state — FORMULAS §A10 (hysteresis + per-direction cooldown).

    Alerts live as ``OpenAlert`` objects; DB insert happens once via ``export()``.
    """

    cooldown_min: float
    min_hold_bars: int = 3
    by_type: dict[str, OpenAlert] = field(default_factory=dict)
    all_alerts: list[OpenAlert] = field(default_factory=list)
    _next_id: int = 1
    # Candidate direction streak (§A10 hysteresis)
    _cand_dir: Direction | None = None
    _cand_hold: int = 0
    _cand_cls: str | None = None
    # Last event time per direction for shared cooldown
    _dir_last_ts: dict[str, datetime] = field(default_factory=dict)
    # Closed alert object per direction (for reopen within cooldown)
    _dir_closed: dict[str, OpenAlert] = field(default_factory=dict)

    def _alloc(self) -> int:
        i = self._next_id
        self._next_id += 1
        return i

    def _in_cooldown(self, last_ts: datetime, now: datetime) -> bool:
        return now < last_ts + timedelta(minutes=self.cooldown_min)

    def _dir_key(self, direction: Direction) -> str:
        return direction

    def _reset_candidate(self) -> None:
        self._cand_dir = None
        self._cand_hold = 0
        self._cand_cls = None

    def _bump_candidate(self, direction: Direction, class_cls: str) -> None:
        if self._cand_dir == direction:
            self._cand_hold += 1
        else:
            self._cand_dir = direction
            self._cand_hold = 1
        self._cand_cls = class_cls

    def _cusum_dominates(self, direction: Direction, explanation: AlertExplanation) -> bool:
        """Opposite CUSUM exceeds h and dominates (FORMULAS §A6 / §A10 flip)."""
        h = float(explanation.h)
        sp = float(explanation.s_pos)
        sn = float(explanation.s_neg)
        if direction == "BUY":
            return sp > h and sp >= sn
        return sn > h and sn > sp

    def active_classification(self) -> OpenAlert | None:
        for t, a in self.by_type.items():
            if t in CLASSIFICATION_TYPES and a.ended_at is None:
                return a
        return None

    def export(self) -> list[OpenAlert]:
        """Unique alert objects created this session (one row each)."""
        return list(self.all_alerts)

    def _end_active(
        self,
        active: OpenAlert,
        ts: datetime,
        events: list[AlertEvent],
        *,
        explanation: AlertExplanation | None = None,
        suppress: str | None = None,
    ) -> None:
        active.ended_at = ts
        if explanation is not None and suppress:
            active.explanation = explanation.model_copy(
                update={"suppress_reason": suppress}
            )
        events.append(AlertEvent("end", active))
        if active.direction is not None:
            dk = self._dir_key(active.direction)
            self._dir_last_ts[dk] = ts
            self._dir_closed[dk] = active

    def _emit_or_reopen(
        self,
        *,
        class_cls: str,
        direction: Direction,
        ts: datetime,
        explanation: AlertExplanation,
        severity: Severity,
        events: list[AlertEvent],
        parent_id: int | None = None,
        action: str = "insert",
    ) -> None:
        dk = self._dir_key(direction)
        closed = self._dir_closed.get(dk)
        last = self._dir_last_ts.get(dk)
        if (
            closed is not None
            and closed.ended_at is not None
            and last is not None
            and self._in_cooldown(closed.ts, ts)
        ):
            # Reopen same row within per-direction cooldown
            closed.ts = ts
            closed.ended_at = None
            closed.alert_type = class_cls
            closed.explanation = _start_window(explanation)
            closed.severity = severity
            closed.direction = direction
            self.by_type[class_cls] = closed
            # Drop stale type key if subclass changed
            for t, a in list(self.by_type.items()):
                if a is closed and t != class_cls:
                    del self.by_type[t]
            events.append(AlertEvent("reopen", closed))
            self._dir_last_ts[dk] = ts
            return
        if last is not None and self._in_cooldown(last, ts) and closed is None:
            return
        if last is not None and self._in_cooldown(last, ts) and action == "insert":
            # Still in cooldown and no reopenable row
            return
        alert = OpenAlert(
            alert_id=self._alloc(),
            alert_type=class_cls,
            ts=ts,
            severity=severity,
            explanation=_start_window(explanation),
            parent_alert_id=parent_id,
            direction=direction,
        )
        self.by_type[class_cls] = alert
        self.all_alerts.append(alert)
        self._dir_last_ts[dk] = ts
        self._dir_closed.pop(dk, None)
        events.append(AlertEvent(action, alert))  # type: ignore[arg-type]

    def on_bar_class(
        self,
        *,
        cls: str | None,
        ts: datetime,
        explanation: AlertExplanation,
        severity: Severity,
        block_alerts: bool = False,
    ) -> list[AlertEvent]:
        """FORMULAS §A10 — hysteresis on direction; cooldown per direction."""
        events: list[AlertEvent] = []
        if block_alerts:
            active = self.active_classification()
            if active is not None:
                self._end_active(
                    active, ts, events, explanation=explanation, suppress="INSUFFICIENT_BASELINE"
                )
            self._reset_candidate()
            return events

        active = self.active_classification()
        class_cls = cls if cls in CLASSIFICATION_TYPES else None
        direction = class_flow_direction(class_cls) if class_cls else None
        if direction is not None:
            explanation = explanation.model_copy(update={"direction": direction})

        # Neutral / no class → end active, clear streak
        if class_cls is None or direction is None:
            self._reset_candidate()
            if active is not None:
                self._end_active(active, ts, events)
            return events

        self._bump_candidate(direction, class_cls)
        held = self._cand_hold >= self.min_hold_bars
        dominates = self._cusum_dominates(direction, explanation)

        # Active same direction: escalate or stay (no new alert on subclass change)
        if active is not None and active.direction == direction:
            if is_escalation(active.alert_type, class_cls):
                self._end_active(active, ts, events)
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
                # clear old type key
                for t, a in list(self.by_type.items()):
                    if a is active:
                        del self.by_type[t]
                self.all_alerts.append(child)
                self._dir_last_ts[self._dir_key(direction)] = ts
                events.append(AlertEvent("escalate", child))
                return events
            # Same or non-escalating subclass — refresh only
            active.explanation = _accumulate_window(active.explanation, explanation)
            active.severity = severity
            return events

        # Active opposite direction → flip only after hold + dominate
        if active is not None and active.direction != direction:
            if held and dominates:
                self._end_active(active, ts, events)
                # Clear buy/sell type keys for ended alert
                for t, a in list(self.by_type.items()):
                    if a is active:
                        del self.by_type[t]
                self._emit_or_reopen(
                    class_cls=class_cls,
                    direction=direction,
                    ts=ts,
                    explanation=explanation,
                    severity=severity,
                    events=events,
                )
            # else keep active; waiting for opposite hold
            return events

        # No active — emit after hold
        if held and dominates:
            self._emit_or_reopen(
                class_cls=class_cls,
                direction=direction,
                ts=ts,
                explanation=explanation,
                severity=severity,
                events=events,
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
