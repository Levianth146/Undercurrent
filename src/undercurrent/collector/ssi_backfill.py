"""SSI history backfill CLI — laptop only, fake-client injectable for tests.

F013: no eager ssi_sdk import; bronze append-only; manifest-gated incremental.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.collector.bronze_writer import BronzeWriter, read_bronze_file
from undercurrent.collector.ssi_manifest import CoverageManifest, default_manifest_path
from undercurrent.collector.ssi_planner import (
    FetchWindow,
    full_history_windows,
    plan_windows,
)
from undercurrent.collector.ssi_rebase import (
    DETAIL_KEYS,
    RebaseGate,
    accepted_records,
    append_marker,
    check_failed_details,
    detect,
    forced_details,
    fsync_path,
    full_history_failure,
    pending_symbols,
    read_markers,
    save_pending,
)
from undercurrent.collector.ssi_report import (
    classify_overlap,
    exchanges_from_bronze_rows,
    find_jumps,
    load_market_rules,
    parse_trading_date,
    render_report,
    rows_from_payload,
    session_map_from_bronze_rows,
    split_missing_pre_listing,
    weekday_calendar,
    write_report,
)
from undercurrent.collector.ssi_universe import (
    equities_from_ssi_bronze_and_manifest,
    resolve_pull_universe,
)
from undercurrent.common.clock import now_hcm, session_date_of
from undercurrent.common.settings import Settings, get_settings
from undercurrent.dq.corporate_action import load_thresholds
from undercurrent.providers.ssi.auth import AuthError, SsiAuth

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_PARTIAL = 2
EXIT_AUTH = 3
EXIT_SYSTEMIC = 4

# src/undercurrent/collector/ssi_backfill.py → repo root
_REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class BronzeFileSnap:
    size: int
    sha256: str


@dataclass
class RunState:
    failures: list[str] = field(default_factory=list)
    consecutive_symbol_fails: int = 0
    exit_code: int = EXIT_OK
    reason: str = "OK"
    bronze_snapshots: dict[Path, BronzeFileSnap] = field(default_factory=dict)
    empty_windows: list[str] = field(default_factory=list)


def _sha256_prefix(path: Path, nbytes: int) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        remaining = nbytes
        while remaining > 0:
            chunk = fh.read(min(65536, remaining))
            if not chunk:
                break
            h.update(chunk)
            remaining -= len(chunk)
    return h.hexdigest()


def _snapshot_ssi_bronze(bronze_dir: Path) -> dict[Path, BronzeFileSnap]:
    """Snapshot only bronze/*/SSI/* files as (size, sha256 of full content)."""
    out: dict[Path, BronzeFileSnap] = {}
    if not bronze_dir.is_dir():
        return out
    for day_dir in bronze_dir.iterdir():
        ssi_dir = day_dir / "SSI"
        if not ssi_dir.is_dir():
            continue
        for p in ssi_dir.glob("*.jsonl.zst"):
            size = p.stat().st_size
            out[p] = BronzeFileSnap(size=size, sha256=_sha256_prefix(p, size))
    return out


def assert_bronze_unchanged(
    before: dict[Path, BronzeFileSnap], bronze_dir: Path
) -> None:
    """FR-012: prior SSI bronze must grow by append only (prefix hash stable)."""
    for path, snap in before.items():
        if not path.is_file():
            raise AssertionError(f"bronze file removed: {path}")
        new_size = path.stat().st_size
        if new_size < snap.size:
            raise AssertionError(f"bronze truncated: {path}")
        prefix_hash = _sha256_prefix(path, snap.size)
        if prefix_hash != snap.sha256:
            raise AssertionError(f"bronze rewritten: {path}")


async def fetch_window(client: Any, window: FetchWindow) -> dict[str, Any]:
    if window.kind == "index":
        result = await client.get_index_summary_historical(
            window.symbol, window.start, window.end
        )
    else:
        result = await client.get_securities_summary_historical(
            window.symbol, window.start, window.end
        )
    if not isinstance(result, dict):
        raise TypeError("SSI response must be a dict")
    return result


def append_bronze(
    writer: BronzeWriter,
    *,
    conn_id: str,
    window: FetchWindow,
    payload: dict[str, Any],
    session_date: date | None = None,
    recv_ts: datetime | None = None,
) -> Path:
    ts = recv_ts or now_hcm()
    topic = "ssi_index_daily" if window.kind == "index" else "ssi_daily"
    call = (
        "get_index_summary_historical"
        if window.kind == "index"
        else "get_securities_summary_historical"
    )
    rec = BronzeFrameRecord(
        provider="SSI",
        topic=topic,
        recv_ts=ts,
        session_date=session_date or session_date_of(ts),
        conn_id=conn_id,
        seq=writer.next_seq(conn_id),
        encoding="json",
        payload_json=payload,
        key=window.symbol,
        request={
            "call": call,
            "symbol": window.symbol,
            "from": window.start.isoformat(),
            "to": window.end.isoformat(),
        },
        v=1,
    )
    return writer.write(rec)


def _flush(
    writer: BronzeWriter,
    manifest: CoverageManifest,
    manifest_path: Path,
    state: RunState,
    bronze_dir: Path,
) -> None:
    writer.flush()
    writer.close()
    manifest.save(manifest_path)
    assert_bronze_unchanged(state.bronze_snapshots, bronze_dir)


def _load_all_ssi_bronze(bronze_dir: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not bronze_dir.is_dir():
        return rows
    for p in bronze_dir.rglob("ssi_*.jsonl.zst"):
        rows.extend(read_bronze_file(p))
    return rows


def _write_quality_report(
    settings: Settings,
    bronze_dir: Path,
    start_d: date,
    until_d: date,
    universe: Any,
    prior_rows_list: list[dict[str, Any]],
    state: RunState,
    *,
    run_symbols: list[str],
) -> Path:
    """Quality report scoped to symbols planned in this run; universe origins stay full."""
    scope = list(dict.fromkeys(run_symbols))  # stable unique
    scope_set = set(scope)
    rules = load_market_rules(Path(settings.market_rules_config))
    holidays = {date.fromisoformat(str(h)) for h in (rules.get("holidays") or [])}
    cal = weekday_calendar(start_d, until_d, holidays)
    all_rows = _load_all_ssi_bronze(bronze_dir)
    sessions = session_map_from_bronze_rows(all_rows)
    prior_map = session_map_from_bronze_rows(prior_rows_list)
    overlap_keys = {
        k: v for k, v in sessions.items() if k in prior_map and k[0] in scope_set
    }
    overlaps = classify_overlap(prior_map, overlap_keys) if prior_map else []
    index_set = set(universe.indexes)
    equity_in_scope = {s for s in scope if s not in index_set}
    symbol_exchange = exchanges_from_bronze_rows(all_rows)
    jumps = find_jumps(
        {k: v for k, v in sessions.items() if k[0] in equity_in_scope},
        rules=rules,
        exchange="HOSE",
        equity_symbols=equity_in_scope,
        symbol_exchange=symbol_exchange,
    )
    sessions_per: dict[str, int] = {}
    missing: dict[str, list[date]] = {}
    pre_listing: dict[str, list[date]] = {}
    for sym in scope:
        dates = sorted(d for (s, d) in sessions if s == sym)
        sessions_per[sym] = len(dates)
        have = set(dates)
        miss, pre = split_missing_pre_listing(cal, have)
        missing[sym] = miss
        pre_listing[sym] = pre
    suspicious: list[str] = []
    # OHLC / zero-volume: equities only (SecuritiesSummary). Indexes have no OHLC.
    for (sym, d), row in sessions.items():
        if sym not in equity_in_scope:
            continue
        o = row.get("open_price")
        h = row.get("high_price")
        low = row.get("low_price")
        c = row.get("close_price")
        vol = row.get("total_match")
        try:
            fo, fh, fl, fc = float(o or 0), float(h or 0), float(low or 0), float(c or 0)
            if min(fo, fh, fl, fc) <= 0:
                suspicious.append(f"{sym} {d}: non-positive price")
            if not (fl <= fo <= fh and fl <= fc <= fh):
                suspicious.append(f"{sym} {d}: OHLC inconsistency")
        except (TypeError, ValueError):
            pass
        try:
            if float(vol or -1) == 0:
                suspicious.append(f"{sym} {d}: zero volume")
        except (TypeError, ValueError):
            pass
    body = render_report(
        run_date=until_d,
        universe_origins=universe.origins,
        neo_message=universe.neo_unavailable_message,
        diffs=universe.diffs,
        sessions_per_symbol=sessions_per,
        missing=missing,
        overlaps=overlaps,
        jumps=jumps,
        suspicious=suspicious,
        failures=state.failures,
        empty_windows=list(state.empty_windows),
        run_symbols=scope,
        pre_listing=pre_listing,
    )
    report_dir = Path(settings.ssi_report_dir)
    if not report_dir.is_absolute():
        report_dir = _REPO_ROOT / report_dir
    stamp = now_hcm().strftime("%Y-%m-%d-%H%M")
    path = report_dir / f"backfill-{stamp}.md"
    return write_report(path, body)


async def run_backfill(
    *,
    settings: Settings,
    client: Any,
    days: int = 400,
    until: date | None = None,
    symbols: list[str] | None = None,
    skip_indexes: bool = False,
    dry_run: bool = False,
    report_only: bool = False,
    full_history: str | None = None,
    auth: SsiAuth | None = None,
) -> int:
    """Fetch SSI daily history into bronze.

    ``full_history`` refetches one equity's whole stored history. A symbol whose
    history SSI rewrote (CORPORATE_ACTION_REBASE) gets that in the same run, and
    stays pending until a complete, consistent refetch is committed.
    """
    bronze_dir = Path(settings.bronze_dir)
    manifest_path = default_manifest_path(bronze_dir)
    until_d = until or now_hcm().date()
    start_d = until_d - timedelta(days=max(1, days) - 1)
    state = RunState()

    def _offline_equities(universe: Any, index_list: list[str]) -> list[str]:
        """Config extras + last SSI universe from manifest/bronze."""
        idx = set(index_list)
        offline = equities_from_ssi_bronze_and_manifest(bronze_dir, indexes=idx)
        merged = sorted(set(universe.equities) | set(offline))
        return [s for s in merged if s not in idx]

    full_history = full_history.strip().upper() if full_history else None
    if full_history:
        symbols, skip_indexes = [full_history], True

    if report_only:
        universe = resolve_pull_universe(
            bronze_dir=bronze_dir,
            universe_config=Path(settings.universe_config),
            ssi_constituents={"data": []},
        )
        index_list: list[str] = [] if skip_indexes else list(universe.indexes)
        if symbols is not None:
            equity_list = symbols
        else:
            equity_list = _offline_equities(universe, index_list)
        _write_quality_report(
            settings,
            bronze_dir,
            start_d,
            until_d,
            universe,
            [],
            state,
            run_symbols=equity_list + index_list,
        )
        print("reason=OK")
        return EXIT_OK

    try:
        constituents = await client.get_securities_info_by_index("VN30")
    except Exception as exc:  # noqa: BLE001
        constituents = {"data": []}
        state.failures.append(f"constituents: {type(exc).__name__}")

    universe = resolve_pull_universe(
        bronze_dir=bronze_dir,
        universe_config=Path(settings.universe_config),
        ssi_constituents=constituents,
    )
    index_list = [] if skip_indexes else list(universe.indexes)
    if symbols is not None:
        equity_list = symbols
    elif dry_run:
        print("equities unknown offline; using config/bronze universe")
        equity_list = _offline_equities(universe, index_list)
    else:
        equity_list = list(universe.equities) or _offline_equities(universe, index_list)

    manifest = CoverageManifest.load(manifest_path)
    prior_bronze_rows = _load_all_ssi_bronze(bronze_dir)
    gate = RebaseGate(read_markers(bronze_dir))
    prior = _series_by_symbol(accepted_records(prior_bronze_rows, gate))
    pending = pending_symbols(bronze_dir)
    if full_history and not prior.get(full_history):
        print(f"reason=USAGE no stored SSI history for {full_history}")
        return EXIT_USAGE
    if symbols is None:
        equity_list += sorted(set(pending) - set(equity_list))
    # Pending (or forced) symbols fetch their whole stored history instead of gaps/overlap.
    full_syms = {s for s in equity_list if prior.get(s) and (s in pending or s == full_history)}

    def _full_windows(sym: str) -> list[FetchWindow]:
        return full_history_windows(symbol=sym, start=min(prior[sym]), end=until_d)

    windows: list[FetchWindow] = []
    for sym in equity_list:
        if sym in full_syms:
            windows.extend(_full_windows(sym))
            continue
        windows.extend(
            plan_windows(
                symbol=sym,
                kind="equity",
                target_start=start_d,
                target_end=until_d,
                manifest=manifest,
            )
        )
    for idx in index_list:
        windows.extend(
            plan_windows(
                symbol=idx,
                kind="index",
                target_start=start_d,
                target_end=until_d,
                manifest=manifest,
            )
        )

    if dry_run:
        for w in windows:
            call = (
                "get_index_summary_historical"
                if w.kind == "index"
                else "get_securities_summary_historical"
            )
            print(
                f"{call} symbol={w.symbol} from={w.start} to={w.end} reason={w.reason.value}"
            )
        print(f"reason=OK windows={len(windows)}")
        return EXIT_OK

    if auth is not None:
        try:
            auth.ensure_session()
        except AuthError as exc:
            print(f"reason={exc.reason}")
            return EXIT_AUTH if exc.reason == "AUTH" else EXIT_USAGE

    conn_id = uuid.uuid4().hex[:12]
    writer = BronzeWriter(bronze_dir)
    state.bronze_snapshots = _snapshot_ssi_bronze(bronze_dir)
    # One bronze day per run: a rebase's rows and markers never straddle midnight.
    run_day = session_date_of(now_hcm())
    rules = load_market_rules(Path(settings.market_rules_config))
    thresholds = load_thresholds()

    Fetched = tuple[FetchWindow, dict[str, Any], datetime]  # window, payload, received
    row_files: set[Path] = set()

    def _write(item: Fetched) -> None:
        window, payload, received = item
        row_files.add(
            append_bronze(
                writer,
                conn_id=conn_id,
                window=window,
                payload=payload,
                session_date=run_day,
                recv_ts=received,
            )
        )

    async def _fetch(
        todo: list[FetchWindow], sink: Callable[[Fetched], None], got: dict[date, Any]
    ) -> bool:
        """Hand each response to ``sink`` and collect date → raw row. True = all ok."""
        for w in todo:
            try:
                payload = await fetch_window(client, w)
                sink((w, payload, now_hcm()))
                rows = rows_from_payload(payload)
                # Empty responses still count as covered (provider had nothing).
                if not rows:
                    state.empty_windows.append(
                        f"{w.symbol} {w.start.isoformat()}:{w.end.isoformat()}"
                    )
                got.update(_by_date(rows))
                manifest.add_coverage(w.symbol, w.start, w.end)
            except AuthError:
                raise
            except Exception as exc:  # noqa: BLE001
                state.failures.append(f"{w.symbol} {w.start}:{w.end} {type(exc).__name__}")
                state.exit_code = EXIT_PARTIAL
                state.reason = "PARTIAL"
                return False
        return True

    def _begin(sym: str, details: dict[str, Any]) -> None:
        """Intent marker: on disk before any row of this attempt that changes history."""
        append_marker(
            writer, conn_id=conn_id, session_date=run_day, symbol=sym,
            phase="begin", details=details,
        )
        pending[sym] = {**details, "detected_on": run_day.isoformat()}
        save_pending(bronze_dir, pending)

    def _conclude(sym: str, complete: bool, got: dict[date, Any]) -> None:
        """Close the marker only for a complete and consistent full history."""
        failure: str | None = "window failed"
        if complete:
            try:
                failure = full_history_failure(
                    sym, prior=prior[sym], fetched=got, rules=rules, thresholds=thresholds
                )
            except Exception as exc:  # noqa: BLE001
                failure = f"check failed: {type(exc).__name__}"
        if failure is None:
            for path in sorted(row_files):  # rows durable before the marker closes
                fsync_path(path)
            append_marker(
                writer, conn_id=conn_id, session_date=run_day, symbol=sym,
                phase="commit", details={"n_rows": len(got)},
            )
            pending.pop(sym, None)
            print(f"rebase symbol={sym} status=committed rows={len(got)}")
        else:
            pending[sym]["failure"] = failure
            print(f"rebase symbol={sym} status=pending failure={failure}")
        save_pending(bronze_dir, pending)

    def _check(sym: str, kind: str, got: dict[date, Any]) -> dict[str, Any] | None:
        if kind != "equity" or not prior.get(sym):
            return None
        try:
            return detect(
                sym, prior=prior[sym], fetched=got, rules=rules, thresholds=thresholds
            )
        except Exception as exc:  # noqa: BLE001 — raw rows must still reach bronze
            state.failures.append(f"{sym} rebase check {type(exc).__name__}")
            return check_failed_details()

    async def _fetch_symbol(sym: str, todo: list[FetchWindow]) -> bool:
        """Fetch one symbol; run the full-history protocol when needed. False = failed."""
        got: dict[date, Any] = {}
        row_files.clear()
        if sym in full_syms:
            previous = {k: v for k, v in pending.get(sym, {}).items() if k in DETAIL_KEYS}
            _begin(sym, previous or forced_details())
            complete = await _fetch(todo, _write, got)
            _conclude(sym, complete, got)
            return complete

        # Rows are held in memory until we know whether they rewrite history.
        buffered: list[Fetched] = []

        def _check_then_write() -> dict[str, Any] | None:
            found = _check(sym, todo[0].kind, got)
            if found is not None:
                _begin(sym, found)
            for item in buffered:
                _write(item)
            return found

        try:
            complete = await _fetch(todo, buffered.append, got)
        except AuthError:
            _check_then_write()
            raise
        if _check_then_write() is None:
            return complete
        if complete:
            got = {}
            complete = await _fetch(_full_windows(sym), _write, got)
        _conclude(sym, complete, got)
        return complete

    by_symbol: dict[str, list[FetchWindow]] = {}
    for w in windows:
        by_symbol.setdefault(w.symbol, []).append(w)

    for sym, sym_windows in by_symbol.items():
        try:
            sym_failed = not await _fetch_symbol(sym, sym_windows)
        except AuthError:
            _flush(writer, manifest, manifest_path, state, bronze_dir)
            print("reason=AUTH")
            return EXIT_AUTH
        if sym_failed:
            state.consecutive_symbol_fails += 1
            if state.consecutive_symbol_fails >= 3:
                _flush(writer, manifest, manifest_path, state, bronze_dir)
                print("reason=SYSTEMIC")
                return EXIT_SYSTEMIC
        else:
            state.consecutive_symbol_fails = 0

    _flush(writer, manifest, manifest_path, state, bronze_dir)
    _write_quality_report(
        settings,
        bronze_dir,
        start_d,
        until_d,
        universe,
        prior_bronze_rows,
        state,
        run_symbols=equity_list + index_list,
    )
    if set(pending) & set(equity_list):
        state.exit_code, state.reason = EXIT_PARTIAL, "REBASE_PENDING"
    print(f"reason={state.reason}")
    return state.exit_code


def _by_date(rows: list[dict[str, Any]]) -> dict[date, Any]:
    out: dict[date, Any] = {}
    for row in rows:
        raw = row.get("trading_date")
        d = parse_trading_date(str(raw)) if raw else None
        if d is not None:
            out[d] = row
    return out


def _series_by_symbol(records: list[dict[str, Any]]) -> dict[str, dict[date, Any]]:
    """symbol → session_date → latest raw row among ``records``."""
    out: dict[str, dict[date, Any]] = {}
    for (sym, d), row in session_map_from_bronze_rows(records).items():
        out.setdefault(sym, {})[d] = row
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="SSI daily history backfill (laptop)")
    p.add_argument("--days", type=int, default=400)
    p.add_argument("--until", type=str, default=None, help="YYYY-MM-DD")
    p.add_argument("--symbols", type=str, default=None, help="comma-separated")
    p.add_argument(
        "--full-history",
        type=str,
        default=None,
        metavar="SYMBOL",
        help="refetch one equity's whole stored history (applied only if complete)",
    )
    p.add_argument("--skip-indexes", action="store_true")
    p.add_argument("--bronze-dir", type=str, default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--report-only", action="store_true")
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    if args.bronze_dir:
        settings.bronze_dir = args.bronze_dir
    until = date.fromisoformat(args.until) if args.until else None
    symbols = (
        [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    )

    if args.dry_run or args.report_only:

        class _EmptyClient:
            async def get_securities_info_by_index(self, index: str = "VN30") -> dict[str, Any]:
                return {"data": []}

            async def get_securities_summary_historical(
                self, symbol: str, from_d: date, to_d: date
            ) -> dict[str, Any]:
                return {"data": []}

            async def get_index_summary_historical(
                self, index: str, from_d: date, to_d: date
            ) -> dict[str, Any]:
                return {"data": []}

        code = asyncio.run(
            run_backfill(
                settings=settings,
                client=_EmptyClient(),
                days=args.days,
                until=until,
                symbols=symbols,
                skip_indexes=args.skip_indexes,
                dry_run=args.dry_run,
                report_only=args.report_only,
                full_history=args.full_history,
            )
        )
        raise SystemExit(code)

    try:
        import ssi_sdk  # noqa: F401
    except ImportError:
        print("reason=USAGE missing optional extra [ssi]")
        raise SystemExit(EXIT_USAGE) from None

    from undercurrent.common.sentry_setup import (
        capture_ops_failure,
        init_sentry,
        register_secret,
        register_secrets_from_settings,
    )
    from undercurrent.providers.ssi.auth import SsiAuth
    from undercurrent.providers.ssi.rest import SdkTransport, SsiRestClient

    init_sentry(
        dsn=settings.sentry_dsn_collector,
        server_name="collector-ec2",
        environment=settings.sentry_environment,
        settings=settings,
    )
    register_secrets_from_settings(settings)
    auth = SsiAuth(settings)
    try:
        auth.ensure_session()
    except AuthError as exc:
        capture_ops_failure(
            "ssi_login_failed",
            exc=exc,
            fingerprint=["collector", "ssi-login"],
            reason=exc.reason,
        )
        print(f"reason={exc.reason}")
        raise SystemExit(EXIT_AUTH if exc.reason == "AUTH" else EXIT_USAGE) from None
    # Register live SSI token if present on the auth object.
    for attr in ("access_token", "token", "bearer_token"):
        register_secret(getattr(auth, attr, None))
    transport = SdkTransport(auth)
    client = SsiRestClient(transport=transport, auth=auth, rate=1.0)
    code = asyncio.run(
        run_backfill(
            settings=settings,
            client=client,
            days=args.days,
            until=until,
            symbols=symbols,
            skip_indexes=args.skip_indexes,
            full_history=args.full_history,
            auth=None,  # already authenticated above
        )
    )
    raise SystemExit(code)


if __name__ == "__main__":
    main()
