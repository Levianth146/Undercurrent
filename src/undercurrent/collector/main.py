"""Collector entrypoint — LIVE NEO bronze capture (F001)."""

from __future__ import annotations

import argparse
import asyncio
import base64
import contextlib
import uuid
from collections.abc import Awaitable, Callable
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

import yaml

from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.collector.bronze_writer import BronzeWriter
from undercurrent.collector.coverage import CoverageTracker
from undercurrent.collector.dq_sink import DqIssue, DqSink
from undercurrent.collector.health import (
    CollectorHealthSnapshot,
    HealthPublisher,
    RollingMsgRate,
)
from undercurrent.collector.rate_limiter import AsyncTokenBucket
from undercurrent.collector.session_phase import SessionPhaseBook
from undercurrent.collector.universe import (
    WatchedUniverse,
    diff_universe,
    equities_from_stock_detail_by_index,
    full_universe_detail,
    pick_front_next_futures,
)
from undercurrent.common.clock import now_hcm, session_date_of
from undercurrent.common.logging import configure_logging, get_logger
from undercurrent.common.sentry_setup import (
    capture_ops_failure,
    init_sentry,
    register_secret,
)
from undercurrent.common.settings import Settings, get_settings
from undercurrent.providers.neo.auth import ProviderSession
from undercurrent.providers.neo.auth import login as neo_login
from undercurrent.providers.neo.decode import DecodeSuccess, decode_frame
from undercurrent.providers.neo.peek import peek_frame
from undercurrent.providers.neo.rest import NeoRestClient
from undercurrent.providers.neo.stream import (
    NeoStreamClient,
    WsFrame,
    build_stock_info_batches,
)
from undercurrent.providers.neo.topics import load_type_id_map

log = get_logger("collector")

LoginFn = Callable[..., Awaitable[ProviderSession]]


def load_universe_config(path: str) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def topic_for_peek(
    type_id: int | None,
    key: str | None,
    type_ids: dict[int, str],
    equity_keys: set[str] | None,
) -> str:
    """Map raw type byte → bronze topic. Unknown → type_raw_<hex>."""
    del key, equity_keys  # key unused for topic naming (coverage still uses key)
    if type_id is None:
        return "type_unknown"
    if type_id in type_ids:
        return type_ids[type_id]
    return f"type_raw_{type_id:02x}"


def record_text_frame(
    writer: BronzeWriter, *, conn_id: str, text: str, recv_ts: datetime
) -> None:
    rec = BronzeFrameRecord(
        provider="NEO",
        topic="_text",
        recv_ts=recv_ts,
        session_date=session_date_of(recv_ts),
        conn_id=conn_id,
        seq=writer.next_seq(conn_id),
        encoding="json",
        payload_json={"raw": text},
    )
    writer.write(rec)


def _is_handshake_auth_reject(exc: BaseException) -> bool:
    text = f"{type(exc).__name__} {exc}".lower()
    return "401" in text or "403" in text or "unauthorized" in text or "forbidden" in text


def _token_refresh_detail(session: ProviderSession, *, reason: str) -> dict[str, Any]:
    return {
        "reason": reason,
        "iat": session.iat.isoformat() if session.iat else None,
        "exp": session.exp.isoformat() if session.exp else None,
        "expires_in": session.expires_in,
        "expires_at": session.expires_at.isoformat(),
    }


def _mismatch_emitter(dq: DqSink | None) -> Any:
    def _emit(detail: dict[str, Any]) -> None:
        if dq is None:
            return
        ts = now_hcm()
        dq.emit(
            DqIssue(
                code="AUTH_EXPIRY_MISMATCH",
                ts=ts,
                session_date=session_date_of(ts),
                severity="info",
                detail=detail,
            )
        )

    return _emit


async def login(
    *,
    auth_url: str,
    username: str,
    password: str,
    device_id: str,
    refresh_lead_sec: int = 900,
    client: Any = None,
    now: datetime | None = None,
    dq: DqSink | None = None,
) -> ProviderSession:
    """Wrapper around neo login that attaches AUTH_EXPIRY_MISMATCH DQ sink."""
    return await neo_login(
        auth_url=auth_url,
        username=username,
        password=password,
        device_id=device_id,
        refresh_lead_sec=refresh_lead_sec,
        client=client,
        now=now,
        on_expiry_mismatch=_mismatch_emitter(dq),
    )


async def login_with_retry(
    login_fn: LoginFn,
    auth_kwargs: dict[str, Any],
    *,
    dq: DqSink | None = None,
    max_attempts: int = 5,
    backoff_sec: float = 1.0,
) -> ProviderSession:
    """Synchronous re-login with backoff; emits AUTH_REFRESH_FAILED on each failure."""
    last: BaseException | None = None
    kwargs = dict(auth_kwargs)
    if dq is not None and "dq" not in kwargs:
        kwargs["dq"] = dq
    for attempt in range(1, max_attempts + 1):
        try:
            sess = await login_fn(**kwargs)
            register_secret(getattr(sess, "access_token", None))
            return sess
        except Exception as exc:  # noqa: BLE001
            last = exc
            if dq is not None:
                ts = now_hcm()
                dq.emit(
                    DqIssue(
                        code="AUTH_REFRESH_FAILED",
                        ts=ts,
                        session_date=session_date_of(ts),
                        severity="warn",
                        detail={"attempt": attempt, "error": type(exc).__name__},
                    )
                )
            await asyncio.sleep(backoff_sec * attempt)
    assert last is not None
    capture_ops_failure(
        "neo_login_failed",
        exc=last,
        fingerprint=["collector", "neo-login"],
        attempts=max_attempts,
    )
    raise last


async def ensure_fresh_session(
    *,
    session: ProviderSession,
    rest: NeoRestClient,
    stream: NeoStreamClient,
    writer: BronzeWriter,
    conn_id: str,
    login_fn: LoginFn,
    auth_kwargs: dict[str, Any],
    handshake_rejected: bool,
    dq: DqSink,
    backoff_sec: float = 1.0,
    now: datetime | None = None,
) -> ProviderSession:
    """Before connect: re-login if token near/past expiry or last handshake was 401/403.

    Never reconnect with an expired (or within-lead) token.
    """
    clock = now if now is not None else now_hcm()
    need = (
        handshake_rejected
        or session.should_refresh_at(clock)
        or session.is_expired_at(clock)
    )
    if not need:
        return session
    if handshake_rejected:
        reason = "handshake_rejected"
    else:
        reason = session.refresh_schedule_reason() or "reconnect"
    new = await login_with_retry(
        login_fn, auth_kwargs, dq=dq, backoff_sec=backoff_sec
    )
    rest.token = new.access_token
    stream.next_handshake_token = new.access_token
    _conn_record(
        writer,
        conn_id=conn_id,
        event="token_refresh",
        detail=_token_refresh_detail(new, reason=reason),
    )
    return new


async def apply_token_refresh(
    *,
    session: ProviderSession,
    rest: NeoRestClient,
    stream: NeoStreamClient,
    writer: BronzeWriter,
    conn_id: str,
    login_fn: LoginFn,
    auth_kwargs: dict[str, Any],
    dq: DqSink | None = None,
    reason: str = "proactive",
) -> ProviderSession:
    """Re-login without closing the live WebSocket; update REST + next handshake token."""
    del session  # replaced entirely
    new = await login_with_retry(login_fn, auth_kwargs, dq=dq, backoff_sec=1.0)
    register_secret(new.access_token)
    rest.token = new.access_token
    stream.next_handshake_token = new.access_token
    _conn_record(
        writer,
        conn_id=conn_id,
        event="token_refresh",
        detail=_token_refresh_detail(new, reason=reason),
    )
    return new


async def resolve_universe(
    rest: NeoRestClient, settings: Settings, today: date
) -> WatchedUniverse:
    cfg = load_universe_config(settings.universe_config)
    idx_payload = await rest.stock_detail_by_index("VN30")
    equities = equities_from_stock_detail_by_index(idx_payload)
    fu_payload = await rest.fu_stock_detail("FUVN30")
    futures = pick_front_next_futures(fu_payload, today=today)
    return WatchedUniverse(
        equities=equities,
        indices=list(cfg.get("indices") or ["VNINDEX", "VN30"]),
        session_markets=["HOSE", "HNX", "FU"],
        futures=futures,
        resolved_at=now_hcm(),
    )


def _conn_record(
    writer: BronzeWriter,
    *,
    conn_id: str,
    event: str,
    detail: dict[str, Any] | None = None,
) -> None:
    ts = now_hcm()
    payload: dict[str, Any] = {"event": event, "detail": detail if isinstance(detail, dict) else {}}
    rec = BronzeFrameRecord(
        provider="NEO",
        topic="_conn",
        recv_ts=ts,
        session_date=session_date_of(ts),
        conn_id=conn_id,
        seq=writer.next_seq(conn_id),
        encoding="json",
        payload_json=payload,
    )
    writer.write(rec)


def _emit_full_universe(
    writer: BronzeWriter,
    *,
    conn_id: str,
    universe: WatchedUniverse,
) -> None:
    """Write `_conn` event=universe with full lists for F003/F013 readers."""
    _conn_record(
        writer,
        conn_id=conn_id,
        event="universe",
        detail=full_universe_detail(universe),
    )


async def write_reconnect_snapshot(
    rest: NeoRestClient,
    writer: BronzeWriter,
    universe: WatchedUniverse,
    *,
    conn_id: str,
    disconnect_interval_ms: int,
    dq: DqSink,
) -> None:
    ts = now_hcm()
    meta = {"reason": "reconnect", "disconnect_interval_ms": disconnect_interval_ms}
    try:
        equity_body = await rest.stock_detail(universe.equities, stock_type="ST")
        fu_body = await rest.fu_stock_detail("FUVN30")
    except Exception as exc:  # noqa: BLE001 — isolate REST; do not tear down WS
        code = "RATE_LIMITED" if "RATE_LIMITED" in str(exc) else "REST_ERROR"
        dq.emit(
            DqIssue(
                code=code,  # type: ignore[arg-type]
                ts=ts,
                session_date=session_date_of(ts),
                severity="warn",
                detail={"where": "rest_snapshot", "error": type(exc).__name__},
            )
        )
        dq.emit(
            DqIssue(
                code="GAP",
                ts=ts,
                session_date=session_date_of(ts),
                severity="warn" if disconnect_interval_ms >= 30_000 else "info",
                detail={"disconnect_interval_ms": disconnect_interval_ms, "snapshot": False},
            )
        )
        return
    for label, body in (("equities", equity_body), ("futures", fu_body)):
        rec = BronzeFrameRecord(
            provider="NEO",
            topic="rest_snapshot",
            recv_ts=ts,
            session_date=session_date_of(ts),
            conn_id=conn_id,
            seq=writer.next_seq(conn_id),
            encoding="json",
            payload_json={"kind": label, "body": _scrub_json(body)},
            meta=meta,
        )
        writer.write(rec)
    dq.emit(
        DqIssue(
            code="GAP",
            ts=ts,
            session_date=session_date_of(ts),
            severity="warn" if disconnect_interval_ms >= 30_000 else "info",
            detail={"disconnect_interval_ms": disconnect_interval_ms},
        )
    )


def _scrub_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k.lower() in {"access_token", "refresh_token", "password", "authorization"}:
                out[k] = "<REDACTED>"
            else:
                out[k] = _scrub_json(v)
        return out
    if isinstance(obj, list):
        return [_scrub_json(x) for x in obj]
    return obj


class CollectorApp:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.writer = BronzeWriter(self.settings.bronze_dir)
        self.dq = DqSink(Path(self.settings.bronze_dir) / "_dq" / "issues.jsonl")
        self.limiter = AsyncTokenBucket(self.settings.neo_rate_limit_rps)
        self.type_ids = load_type_id_map(self.settings.neo_type_ids_config)
        self.phases = SessionPhaseBook.from_yaml(self.settings.market_rules_config)
        self.coverage = CoverageTracker(window_sec=self.settings.coverage_window_sec)
        self.health = HealthPublisher(self.settings.collector_health_path)
        self.session: ProviderSession | None = None
        self.universe: WatchedUniverse | None = None
        self.last_recv: datetime | None = None
        self.msg_rate = RollingMsgRate(window_sec=60.0)
        self.auth_ok = False
        self.streaming = False
        self._disconnect_started: datetime | None = None
        self._last_fut_poll: datetime | None = None
        self._last_oi_poll: datetime | None = None
        self._fu_market_status: str | None = None
        self._coverage_slot: str | None = None
        self._universe_day: date | None = None
        self._force_cont: bool | None = None  # None = phase-aware
        self._handshake_rejected: bool = False
        self._stop: bool = False
        self._active_conn_id: str = "boot"
        self._token_watch_task: asyncio.Task[None] | None = None
        self._rest: NeoRestClient | None = None
        self._stream: NeoStreamClient | None = None
        # Test hook: override sleep in token watcher (fake clock tests)
        self._token_watch_poll_sec: float = 30.0

    async def run(self, *, seconds: float | None = None) -> None:
        configure_logging(self.settings.log_level)
        if not self.settings.neo_username or not self.settings.neo_password:
            ts = now_hcm()
            self.dq.emit(
                DqIssue(
                    code="AUTH_FAILED",
                    ts=ts,
                    session_date=session_date_of(ts),
                    severity="error",
                    detail={"reason": "missing_credentials"},
                )
            )
            capture_ops_failure(
                "neo_missing_credentials",
                fingerprint=["collector", "neo-login"],
                reason="missing_credentials",
            )
            self._publish_health()
            raise SystemExit("NEO_USERNAME/NEO_PASSWORD required")

        try:
            self.session = await login(
                auth_url=self.settings.neo_auth_url,
                username=self.settings.neo_username,
                password=self.settings.neo_password,
                device_id=self.settings.neo_device_id,
                refresh_lead_sec=self.settings.neo_token_refresh_lead_sec,
                dq=self.dq,
            )
        except Exception as exc:  # noqa: BLE001
            capture_ops_failure(
                "neo_login_failed",
                exc=exc,
                fingerprint=["collector", "neo-login"],
            )
            raise
        register_secret(self.session.access_token)
        self.auth_ok = True
        _conn_record(
            self.writer,
            conn_id="boot",
            event="token_refresh",
            detail=_token_refresh_detail(self.session, reason="boot"),
        )
        rest = NeoRestClient(
            base_url=self.settings.neo_base_url,
            token=self.session.access_token,
            device_id=self.settings.neo_device_id,
            limiter=self.limiter,
            dq=self.dq,
        )
        self._rest = rest
        stream = NeoStreamClient(
            host=self.settings.neo_ws_host,
            path=self.settings.neo_ws_path,
            device_id=self.settings.neo_device_id,
            origin=self.settings.neo_origin,
            batch_size=self.settings.neo_sub_batch_size,
        )
        self._stream = stream
        # Single long-lived watcher — independent of streaming / reconnects
        self._token_watch_task = asyncio.create_task(
            self._token_refresh_watch(), name="token_refresh_watch"
        )
        try:
            today = now_hcm().date()
            self.universe = await resolve_universe(rest, self.settings, today=today)
            self._universe_day = today
            self.coverage.expected_equity_keys = set(self.universe.equities)
            self.coverage.expected_futures_keys = set(self.universe.futures_codes)
            # Full membership snapshot for F003/F013 (in addition to later refresh diffs)
            _emit_full_universe(self.writer, conn_id="boot", universe=self.universe)
            await self._stream_loop(rest, stream, seconds=seconds)
        finally:
            self._stop = True
            if self._token_watch_task is not None:
                self._token_watch_task.cancel()
                with contextlib.suppress(Exception, asyncio.CancelledError):
                    await self._token_watch_task
                self._token_watch_task = None
            await rest.aclose()
            self.writer.close()

    def _auth_kwargs(self) -> dict[str, Any]:
        return {
            "auth_url": self.settings.neo_auth_url,
            "username": self.settings.neo_username,
            "password": self.settings.neo_password,
            "device_id": self.settings.neo_device_id,
            "refresh_lead_sec": self.settings.neo_token_refresh_lead_sec,
        }

    def _cont_active(self, now: datetime) -> bool:
        if self._force_cont is not None:
            return self._force_cont
        return self.phases.should_arm_coverage(now)

    async def _token_refresh_watch(self) -> None:
        """Collector-owned watcher: runs until shutdown, ignores streaming state.

        Never cancelled on disconnect/reconnect; uses current REST/stream handles.
        Refresh deadline is session-aware (never inside VN ATO/CONT/ATC windows).
        """
        while not self._stop:
            try:
                sess = self.session
                rest = self._rest
                stream = self._stream
                clock = now_hcm()
                if (
                    sess is not None
                    and rest is not None
                    and stream is not None
                    and sess.should_refresh_at(clock)
                ):
                    reason = sess.refresh_schedule_reason() or "proactive"
                    self.session = await apply_token_refresh(
                        session=sess,
                        rest=rest,
                        stream=stream,
                        writer=self.writer,
                        conn_id=self._active_conn_id or "token",
                        login_fn=login,
                        auth_kwargs=self._auth_kwargs(),
                        dq=self.dq,
                        reason=reason,
                    )
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 — never die
                ts = now_hcm()
                self.dq.emit(
                    DqIssue(
                        code="AUTH_REFRESH_FAILED",
                        ts=ts,
                        session_date=session_date_of(ts),
                        severity="warn",
                        detail={"where": "token_watch", "error": type(exc).__name__},
                    )
                )
                log.warning("token_refresh_watch_error", error=type(exc).__name__)
            await asyncio.sleep(self._token_watch_poll_sec)

    async def _health_ticker(self) -> None:
        """Publish health every 1s so stall detection works when the stream is silent.

        Force reconnect after 2 × stream_stale_sec with no recv during ATO/CONT/ATC
        on a trading day (configs/dq.yaml; silent on BREAK/holiday).
        """
        from undercurrent.collector.stream_stale import (
            load_stream_stale_sec,
            stream_stale,
        )
        from undercurrent.market_rules.rules import session_phase_at

        stale_sec = load_stream_stale_sec()
        while self.streaming and not self._stop:
            self._publish_health()
            now = now_hcm()
            try:
                phase = session_phase_at("HOSE", now)
            except Exception:  # noqa: BLE001
                phase = None
            if stream_stale(
                now=now,
                last_recv_ts=self.last_recv,
                phase=phase,
                stream_stale_sec=2.0 * stale_sec,
            ):
                self.dq.emit(
                    DqIssue(
                        code="STREAM_STALE",
                        ts=now,
                        session_date=session_date_of(now),
                        severity="warn",
                        detail={
                            "stream_stale_sec": stale_sec,
                            "force_reconnect_after_sec": 2.0 * stale_sec,
                            "phase": phase,
                        },
                    )
                )
                # Watchdog: failed to recover within stream_stale window — one event.
                capture_ops_failure(
                    "stream_stale_watchdog",
                    fingerprint=["collector", "stream-stale"],
                    stream_stale_sec=stale_sec,
                    phase=phase,
                )
                # warning — not error: avoid double-send via structlog_sentry_processor
                log.warning(
                    "stream_stale_watchdog",
                    stream_stale_sec=stale_sec,
                    phase=phase,
                )
                self.streaming = False
                return
            await asyncio.sleep(1.0)

    async def _deadline_watch(
        self, stream: NeoStreamClient, deadline_ts: float
    ) -> None:
        """Close the stream when --seconds elapses (independent of frame arrival)."""
        while not self._stop:
            remaining = deadline_ts - now_hcm().timestamp()
            if remaining <= 0:
                self._stop = True
                self.streaming = False
                with contextlib.suppress(Exception):
                    await stream.close()
                return
            await asyncio.sleep(min(0.25, remaining))

    async def _subscribe_all(self, stream: NeoStreamClient) -> None:
        assert self.universe is not None
        for batch in build_stock_info_batches(
            self.universe.equities,
            self.universe.futures_codes,
            self.settings.neo_sub_batch_size,
        ):
            await stream.subscribe("stockInfo", batch)
        await stream.subscribe("marketInfo", self.universe.indices)
        await stream.subscribe("marketVolume", self.universe.indices)
        await stream.subscribe("marketSession", self.universe.session_markets)

    def _should_refresh_universe(self, now: datetime) -> bool:
        """Refresh only on weekdays at/after 08:30 local; once past cutoff per day."""
        local = now.astimezone(self.phases.timezone)
        if local.weekday() >= 5:
            return False
        day = local.date()
        cutoff = datetime.combine(day, time(8, 30), tzinfo=self.phases.timezone)
        if local < cutoff:
            return False
        if self._universe_day != day:
            return True
        resolved = self.universe.resolved_at if self.universe else None
        return resolved is None or resolved < cutoff

    async def _maybe_refresh_universe(
        self, rest: NeoRestClient, stream: NeoStreamClient, conn_id: str, now: datetime
    ) -> None:
        assert self.universe is not None
        if not self._should_refresh_universe(now):
            return
        local = now.astimezone(self.phases.timezone)
        try:
            new_u = await resolve_universe(rest, self.settings, today=local.date())
        except Exception as exc:  # noqa: BLE001
            self.dq.emit(
                DqIssue(
                    code="REST_ERROR",
                    ts=now,
                    session_date=session_date_of(now),
                    severity="warn",
                    detail={"where": "universe_refresh", "error": type(exc).__name__},
                )
            )
            return
        if not new_u.equities or not new_u.futures:
            self.dq.emit(
                DqIssue(
                    code="UNIVERSE_EMPTY_REJECTED",
                    ts=now,
                    session_date=session_date_of(now),
                    severity="warn",
                    detail={
                        "equities": len(new_u.equities),
                        "futures": len(new_u.futures),
                        "kept_equities": len(self.universe.equities),
                        "kept_futures": len(self.universe.futures_codes),
                    },
                )
            )
            # Keep previous universe; never unsubscribe-all. Mark day handled.
            self.universe.resolved_at = local
            self._universe_day = local.date()
            # Still emit full kept universe so F003/F013 readers have a snapshot
            _emit_full_universe(self.writer, conn_id=conn_id, universe=self.universe)
            return
        diff = diff_universe(self.universe, new_u)
        if any(diff.values()):
            removed = diff["equities_removed"] + diff["futures_removed"]
            added = diff["equities_added"] + diff["futures_added"]
            if removed:
                await stream.unsubscribe("stockInfo", removed)
            if added:
                for batch in build_stock_info_batches(
                    diff["equities_added"],
                    diff["futures_added"],
                    self.settings.neo_sub_batch_size,
                ):
                    await stream.subscribe("stockInfo", batch)
            _conn_record(
                self.writer,
                conn_id=conn_id,
                event="universe_refresh",
                detail=diff,
            )
        self.universe = new_u
        self._universe_day = local.date()
        self.coverage.expected_equity_keys = set(new_u.equities)
        self.coverage.expected_futures_keys = set(new_u.futures_codes)
        # Always emit full universe after a successful refresh (F003/F013 readers)
        _emit_full_universe(self.writer, conn_id=conn_id, universe=new_u)

    async def _stream_loop(
        self,
        rest: NeoRestClient,
        stream: NeoStreamClient,
        *,
        seconds: float | None,
    ) -> None:
        assert self.session and self.universe
        deadline_ts = (now_hcm().timestamp() + seconds) if seconds else None
        attempt = 0
        while not self._stop:
            conn_id = uuid.uuid4().hex[:12]
            self._active_conn_id = conn_id
            bg_tasks: list[asyncio.Task[None]] = []
            try:
                # Never handshake with a stale/expired token
                self.session = await ensure_fresh_session(
                    session=self.session,
                    rest=rest,
                    stream=stream,
                    writer=self.writer,
                    conn_id=conn_id,
                    login_fn=login,
                    auth_kwargs=self._auth_kwargs(),
                    handshake_rejected=self._handshake_rejected,
                    dq=self.dq,
                )
                self._handshake_rejected = False
                token = stream.next_handshake_token or self.session.access_token
                _conn_record(self.writer, conn_id=conn_id, event="connecting")
                await stream.connect(token, conn_id)
                self.streaming = True
                if self._disconnect_started is not None:
                    gap_ms = int(
                        (now_hcm() - self._disconnect_started).total_seconds() * 1000
                    )
                    await write_reconnect_snapshot(
                        rest,
                        self.writer,
                        self.universe,
                        conn_id=conn_id,
                        disconnect_interval_ms=gap_ms,
                        dq=self.dq,
                    )
                    self._disconnect_started = None
                _conn_record(self.writer, conn_id=conn_id, event="connected")
                await self._subscribe_all(stream)
                _conn_record(
                    self.writer,
                    conn_id=conn_id,
                    event="subscribed",
                    detail={"equities": len(self.universe.equities)},
                )
                now = now_hcm()
                slot = self.phases.coverage_slot(now)
                if slot:
                    self.coverage.reset_window(now)
                    self._coverage_slot = slot
                attempt = 0
                # Token watcher is collector-owned (started in run); not per connection
                bg_tasks.append(asyncio.create_task(self._health_ticker()))
                if deadline_ts is not None:
                    bg_tasks.append(
                        asyncio.create_task(self._deadline_watch(stream, deadline_ts))
                    )

                async for frame in stream.frames():
                    await self._on_frame(frame, conn_id)
                    await self._coverage_tick(stream, rest, conn_id)
                    await self._oi_poll_tick(rest, conn_id)
                    await self._maybe_refresh_universe(rest, stream, conn_id, now_hcm())
                    if self._stop:
                        break

                if self._stop:
                    self._publish_health()
                    return

                # Normal end of frames() = clean server close → same as disconnect
                self.streaming = False
                if self._disconnect_started is None:
                    self._disconnect_started = now_hcm()
                _conn_record(
                    self.writer,
                    conn_id=conn_id,
                    event="disconnect",
                    detail={"error": "ConnectionClosedOK", "clean": True},
                )
                log.warning("stream_clean_close")
                attempt += 1
                await stream.sleep_backoff(attempt)
            except Exception as exc:  # noqa: BLE001
                if self._stop:
                    self._publish_health()
                    return
                self.streaming = False
                if _is_handshake_auth_reject(exc):
                    self._handshake_rejected = True
                if self._disconnect_started is None:
                    self._disconnect_started = now_hcm()
                clean = type(exc).__name__ in {
                    "ConnectionClosedOK",
                    "ConnectionClosed",
                }
                _conn_record(
                    self.writer,
                    conn_id=conn_id,
                    event="disconnect",
                    detail={"error": type(exc).__name__, "clean": clean},
                )
                log.warning("stream_error", error=type(exc).__name__)
                attempt += 1
                await stream.sleep_backoff(attempt)
            finally:
                self.streaming = False
                for task in bg_tasks:
                    task.cancel()
                    with contextlib.suppress(Exception, asyncio.CancelledError):
                        await task
                bg_tasks.clear()

    async def _on_frame(self, frame: WsFrame, conn_id: str) -> None:
        ts = now_hcm()
        if frame.kind == "text":
            record_text_frame(self.writer, conn_id=conn_id, text=str(frame.data), recv_ts=ts)
            self._note_recv(ts)
            # marketSession LO text? usually binary; still try JSON status
            try:
                import json

                obj = json.loads(str(frame.data))
                status = obj.get("marketStatus") or obj.get("data", {}).get("marketStatus")
                if self.phases.arm_from_market_status(status):
                    text_slot = self.phases.coverage_slot(ts) or "CONT_AM"
                    if self._coverage_slot != text_slot:
                        self.coverage.reset_window(ts)
                        self._coverage_slot = text_slot
            except Exception:  # noqa: BLE001
                pass
            return

        raw = frame.data
        assert isinstance(raw, bytes)
        peek = peek_frame(raw)
        topic = topic_for_peek(
            peek.type_id,
            peek.key,
            self.type_ids,
            set(self.universe.equities) if self.universe else None,
        )
        # Re-arm coverage window before noting keys (first frame in a slot must count).
        if topic == "marketSession":
            self._note_fu_market_session(raw)
            if self.phases.should_arm_coverage(ts):
                ms_slot = self.phases.coverage_slot(ts)
                if ms_slot and self._coverage_slot != ms_slot:
                    self.coverage.reset_window(ts)
                    self._coverage_slot = ms_slot
        clock_slot = self.phases.coverage_slot(ts)
        if clock_slot and clock_slot != self._coverage_slot:
            self.coverage.reset_window(ts)
            self._coverage_slot = clock_slot
        meta: dict[str, Any] = {}
        if peek.error:
            meta["peek_error"] = peek.error
            self.dq.emit(
                DqIssue(
                    code="PEEK_FAIL",
                    ts=ts,
                    session_date=session_date_of(ts),
                    severity="info",
                    detail={"error": peek.error},
                )
            )
        rec = BronzeFrameRecord(
            provider="NEO",
            topic=topic,
            recv_ts=ts,
            session_date=session_date_of(ts),
            conn_id=conn_id,
            seq=self.writer.next_seq(conn_id),
            encoding="b64",
            payload_b64=base64.b64encode(raw).decode("ascii"),
            type_id=peek.type_id,
            key=peek.key,
            meta=meta,
        )
        self.writer.write(rec)
        # equity_coverage_pct: stockInfo keys only (last 60s window vs equities universe)
        if topic == "stockInfo":
            is_fut = bool(
                self.universe and peek.key in set(self.universe.futures_codes)
            )
            self.coverage.note_key(peek.key, is_future=is_fut)
        self._note_recv(ts)

    def _note_recv(self, ts: datetime) -> None:
        self.last_recv = ts
        self.msg_rate.note(ts)

    async def _coverage_tick(
        self, stream: NeoStreamClient, rest: NeoRestClient, conn_id: str
    ) -> None:
        now = now_hcm()
        cont = self._cont_active(now)
        missing = self.coverage.missing_equities(now, cont=cont)
        if missing:
            to_resend = self.coverage.should_resend_batch(missing)
            if to_resend:
                await stream.subscribe("stockInfo", to_resend)
                self.dq.emit(
                    DqIssue(
                        code="SUB_MISSING",
                        ts=now,
                        session_date=session_date_of(now),
                        severity="warn",
                        detail={"keys": to_resend},
                    )
                )
        if self.coverage.futures_silent(now, cont=cont):
            if not self.coverage.futures_fallback_active:
                self.coverage.futures_fallback_active = True
                self.dq.emit(
                    DqIssue(
                        code="FUT_STREAM_MISSING",
                        ts=now,
                        session_date=session_date_of(now),
                        severity="warn",
                        detail={"futures_codes": list(self.coverage.expected_futures_keys)},
                    )
                )
            due = (
                self._last_fut_poll is None
                or (now - self._last_fut_poll).total_seconds()
                >= self.settings.futures_rest_poll_sec
            )
            if not due:
                return
            self._last_fut_poll = now
            try:
                body = await rest.fu_stock_detail("FUVN30")
            except Exception as exc:  # noqa: BLE001
                code = "RATE_LIMITED" if "RATE_LIMITED" in str(exc) else "REST_ERROR"
                self.dq.emit(
                    DqIssue(
                        code=code,  # type: ignore[arg-type]
                        ts=now,
                        session_date=session_date_of(now),
                        severity="warn",
                        detail={"where": "futures_fallback", "error": type(exc).__name__},
                    )
                )
                return
            rec = BronzeFrameRecord(
                provider="NEO",
                topic="rest_snapshot",
                recv_ts=now,
                session_date=session_date_of(now),
                conn_id=conn_id,
                seq=self.writer.next_seq(conn_id),
                encoding="json",
                payload_json={"kind": "futures_fallback", "body": _scrub_json(body)},
                meta={"reason": "fut_stream_missing"},
            )
            self.writer.write(rec)

    def _note_fu_market_session(self, raw: bytes) -> None:
        """Update as-of FU marketStatus from a marketSession frame (best-effort)."""
        try:
            result = decode_frame(raw)
        except Exception:  # noqa: BLE001 — never break the stream on decode
            return
        if not isinstance(result, DecodeSuccess):
            return
        code = str(
            result.fields.get("marketCode") or result.fields.get("rawMarketCode") or ""
        ).upper()
        if code not in {"FU", "FUTURE"}:
            return
        status = str(
            result.fields.get("marketStatus") or result.fields.get("rawMarketStatus") or ""
        ).strip()
        if status:
            self._fu_market_status = status.upper()

    async def _oi_poll_tick(self, rest: NeoRestClient, conn_id: str) -> None:
        """Poll fuStockDetail every FUTURES_OI_POLL_SEC while FU is ATO/LO/ATC.

        Independent of stream health. Failures emit REST_ERROR and never affect the WS.
        """
        now = now_hcm()
        if not self.phases.fu_oi_poll_active(now, fu_market_status=self._fu_market_status):
            return
        due = (
            self._last_oi_poll is None
            or (now - self._last_oi_poll).total_seconds() >= self.settings.futures_oi_poll_sec
        )
        if not due:
            return
        self._last_oi_poll = now
        try:
            body = await rest.fu_stock_detail("FUVN30")
        except Exception as exc:  # noqa: BLE001 — isolate REST; stream continues
            code = "RATE_LIMITED" if "RATE_LIMITED" in str(exc) else "REST_ERROR"
            self.dq.emit(
                DqIssue(
                    code=code,  # type: ignore[arg-type]
                    ts=now,
                    session_date=session_date_of(now),
                    severity="warn",
                    detail={"where": "oi_poll", "error": type(exc).__name__},
                )
            )
            return
        rec = BronzeFrameRecord(
            provider="NEO",
            topic="rest_snapshot",
            recv_ts=now,
            session_date=session_date_of(now),
            conn_id=conn_id,
            seq=self.writer.next_seq(conn_id),
            encoding="json",
            payload_json={"kind": "futures_oi", "body": _scrub_json(body)},
            meta={"reason": "oi_poll"},
        )
        self.writer.write(rec)

    def _publish_health(self) -> None:
        now = now_hcm()
        snap = CollectorHealthSnapshot(
            ts=now,
            auth_ok=self.auth_ok,
            streaming=self.streaming,
            last_recv_ts=self.last_recv,
            msg_per_min=self.msg_rate.rate_per_min(now),
            equity_coverage_pct=self.coverage.equity_coverage_pct(),
            futures_path=(
                "rest_fallback"
                if self.coverage.futures_fallback_active
                else ("stream" if self.coverage.seen_futures_keys else "unknown")
            ),
            last_dq_codes=self.dq.recent_codes(),
        )
        self.health.maybe_write(snap, now=now)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Undercurrent NEO collector")
    parser.add_argument("--seconds", type=float, default=None)
    parser.add_argument(
        "--no-cont",
        action="store_true",
        help="Force coverage checks off (ignore session phase)",
    )
    parser.add_argument(
        "--force-cont",
        action="store_true",
        help="Force coverage checks on (ignore session phase)",
    )
    args = parser.parse_args(argv)
    settings = get_settings()
    init_sentry(
        dsn=settings.sentry_dsn_collector,
        server_name="collector-ec2",
        environment=settings.sentry_environment,
        settings=settings,
    )
    app = CollectorApp(settings=settings)
    if args.no_cont:
        app._force_cont = False
    if args.force_cont:
        app._force_cont = True
    asyncio.run(app.run(seconds=args.seconds))


if __name__ == "__main__":
    main()
