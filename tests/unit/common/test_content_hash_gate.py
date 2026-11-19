"""Content-hash gate: run-scoped fields must not flip acceptance hashes."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from undercurrent.engine.run_id import bars_hash
from undercurrent.store.repositories import book_events_alerts_hash, metrics_alerts_hash


def _metric(*, value: float = 1.5, run_id: str = "REPLAY-x-aaa-bbb") -> dict:
    return {
        "symbol": "HPG",
        "name": "A.zA",
        "ts": datetime(2026, 11, 16, 2, 18, tzinfo=UTC),
        "value": value,
        "run_id": run_id,
        "config_hash": "cfg" * 10 + "abcd",
        "created_at": datetime(2026, 11, 19, 1, 0, tzinfo=UTC),
        "git_sha": "deadbeefcafe",
    }


def _alert(*, severity: str = "WARN", run_id: str = "REPLAY-x-aaa-bbb") -> dict:
    return {
        "symbol": "HPG",
        "alert_type": "A.CUSUM",
        "severity": severity,
        "ts": datetime(2026, 11, 16, 2, 18, tzinfo=UTC),
        "run_id": run_id,
        "config_hash": "cfg" * 10 + "abcd",
        "alert_id": 99,
        "parent_alert_id": 1,
        "_local_id": 7,
        "created_at": datetime(2026, 11, 19, 1, 0, tzinfo=UTC),
        "explanation": {"z_a": 2.0, "opposite_alert_id": 3},
    }


def _event(*, event_id: int = 1, run_id: str = "REPLAY-x-aaa-bbb") -> dict:
    return {
        "event_id": event_id,
        "ts": datetime(2026, 11, 16, 2, 18, tzinfo=UTC),
        "symbol": "VIC",
        "kind": "PULL",
        "side": "ASK",
        "price": 248300.0,
        "qty": 100,
        "details": {"pull_event_ids": [event_id], "net_cancel": 100},
        "config_hash": "cfg" * 10 + "abcd",
        "run_id": run_id,
        "created_at": datetime(2026, 11, 19, 1, 0, tzinfo=UTC),
    }


def test_metrics_alerts_hash_ignores_run_scoped_fields() -> None:
    a = metrics_alerts_hash([_metric(run_id="run-A")], [_alert(run_id="run-A")])
    b = metrics_alerts_hash(
        [_metric(run_id="run-B", value=1.5)],
        [
            {
                **_alert(run_id="run-B"),
                "git_sha": "ffffffffffff",
                "created_at": datetime(2099, 1, 1, tzinfo=UTC),
                "alert_id": 12345,
            }
        ],
    )
    assert a == b


def test_metrics_alerts_hash_changes_on_value_or_severity() -> None:
    base = metrics_alerts_hash([_metric()], [_alert()])
    assert metrics_alerts_hash([_metric(value=9.9)], [_alert()]) != base
    assert metrics_alerts_hash([_metric()], [_alert(severity="CRIT")]) != base


def test_book_events_alerts_hash_ignores_run_scoped_fields() -> None:
    a = book_events_alerts_hash([_event(event_id=1)], [_metric()], [_alert()])
    b = book_events_alerts_hash(
        [_event(event_id=999, run_id="other")],
        [{**_metric(), "run_id": "other", "git_sha": "x" * 12}],
        [{**_alert(), "run_id": "other", "created_at": datetime(2099, 1, 1, tzinfo=UTC)}],
    )
    assert a == b


def test_book_events_alerts_hash_changes_on_qty() -> None:
    base = book_events_alerts_hash([_event()], [_metric()], [_alert()])
    e2 = {**_event(), "qty": 999}
    assert book_events_alerts_hash([e2], [_metric()], [_alert()]) != base


def test_bars_hash_ignores_run_scoped_keeps_config_hash() -> None:
    row = {
        "symbol": "FPT",
        "bar_sec": 60,
        "vol": 100,
        "config_hash": "abc",
        "run_id": "run-1",
        "created_at": datetime(2026, 1, 1, tzinfo=UTC),
        "git_sha": "aaaaaaaaaaaa",
    }
    h1 = bars_hash([row])
    h2 = bars_hash([{**row, "run_id": "run-2", "git_sha": "bbbbbbbbbbbb", "event_id": 9}])
    assert h1 == h2
    h3 = bars_hash([{**row, "vol": 101}])
    assert h3 != h1
    h4 = bars_hash([{**row, "config_hash": "different"}])
    assert h4 != h1


def test_tca_hash_stable_and_changes_on_economics() -> None:
    from undercurrent.execution.simulator import FillSlice
    from undercurrent.execution.tca import build_tca

    fills = [
        FillSlice(
            ts=datetime(2026, 11, 16, 6, 5, tzinfo=UTC),
            px=Decimal("248200"),
            qty=100,
            fee_vnd=Decimal("10"),
            bronze_ref=None,
        )
    ]
    kw = dict(
        side="BUY",
        qty=100,
        fills=fills,
        p_dec=Decimal("248100"),
        p_arr=Decimal("248100"),
        p_end=Decimal("248200"),
        status="FILLED",
        phantom_refused_qty=0,
        phantom_refused_vnd=Decimal(0),
        forecast_impact_bps=(1.0, 2.0),
        forecast_result_hash="fh",
    )
    r1 = build_tca(**kw)  # type: ignore[arg-type]
    r2 = build_tca(**kw)  # type: ignore[arg-type]
    assert r1.tca_hash == r2.tca_hash
    fills_big = [
        FillSlice(
            ts=datetime(2026, 11, 16, 6, 5, tzinfo=UTC),
            px=Decimal("249000"),
            qty=100,
            fee_vnd=Decimal("10"),
            bronze_ref=None,
        )
    ]
    r3 = build_tca(**{**kw, "fills": fills_big, "p_end": Decimal("249000")})  # type: ignore[arg-type]
    assert r3.tca_hash != r1.tca_hash
