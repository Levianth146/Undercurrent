"""portfolio_reset — delete NON-research sim state; re-seed from YAML.

Never targets the named destinational-dev database ``undercurrent`` or
``sim_default`` without --i-am-levianth (+ /dev/tty confirm for sim_default).
"""

from __future__ import annotations

import io
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from sqlalchemy.engine.url import make_url

from undercurrent.common.settings import get_settings
from undercurrent.execution.portfolio_reset import (
    confirm_sim_default_via_tty,
)
from undercurrent.execution.portfolio_reset import (
    main as reset_main,
)
from undercurrent.store import repositories as repos
from undercurrent.store.db import make_engine

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
SCRATCH_CODE = "scratch_portfolio_reset_ut"


def _require_non_dev_db() -> None:
    db = make_url(get_settings().database_url).database or ""
    if db == "undercurrent":
        pytest.skip("refusing unit test against destinational-dev DB 'undercurrent'")
    if db != "undercurrent_test":
        pytest.skip(f"portfolio_reset unit test requires undercurrent_test, got {db!r}")


def test_portfolio_reset_refuses_sim_default_without_i_am_levianth() -> None:
    """Pure guard test — no DB writes."""
    from undercurrent.common import settings as settings_mod
    from undercurrent.store import repositories as repos_mod

    class _Conn:
        pass

    class _Settings:
        database_url = "postgresql+psycopg://u:p@127.0.0.1:5432/undercurrent_test"

    def fake_resolve(_conn: object, _name: str) -> tuple[int, str]:
        return 1, "sim_default"

    monkey = pytest.MonkeyPatch()
    monkey.setattr(repos_mod, "resolve_portfolio_id", fake_resolve)
    monkey.setattr(settings_mod, "get_settings", lambda: _Settings())
    try:
        with pytest.raises(ValueError, match="sim_default"):
            repos_mod.reset_sim_portfolio(
                _Conn(),  # type: ignore[arg-type]
                portfolio_name="sim_default",
                init_path=Path("configs/portfolio_init.yaml"),
                yes=False,
                i_am_levianth=False,
            )
    finally:
        monkey.undo()


def test_insert_sim_order_refuses_explicit_order_id() -> None:
    with pytest.raises(ValueError, match="explicit order_id"):
        repos.insert_sim_order(None, {"order_id": 33, "symbol": "VIC"})  # type: ignore[arg-type]


def test_confirm_sim_default_via_tty_ok_and_reject() -> None:
    assert confirm_sim_default_via_tty(
        tty_in=io.StringIO("sim_default\n"), tty_out=io.StringIO()
    )
    assert not confirm_sim_default_via_tty(
        tty_in=io.StringIO("wrong\n"), tty_out=io.StringIO()
    )
    assert not confirm_sim_default_via_tty(
        tty_in=io.StringIO(""), tty_out=io.StringIO()
    )


def test_cli_sim_default_yes_without_flag_refuses() -> None:
    rc = reset_main(["--portfolio", "sim_default", "--yes"])
    assert rc == 1


def test_cli_sim_default_yes_with_flag_but_no_tty_exits_3(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "undercurrent.execution.portfolio_reset.confirm_sim_default_via_tty",
        lambda: False,
    )
    rc = reset_main(["--portfolio", "sim_default", "--yes", "--i-am-levianth"])
    assert rc == 3


def test_portfolio_reset_refuses_without_yes_and_applies_with_yes() -> None:
    _require_non_dev_db()
    try:
        eng = make_engine()
        with eng.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"db unavailable: {exc}")

    path = Path("configs") / "portfolio_init.yaml"
    if not path.is_file():
        pytest.skip("portfolio_init.yaml missing")

    with eng.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM risk.portfolio_snapshot WHERE portfolio_id IN "
                "(SELECT portfolio_id FROM risk.portfolio WHERE code = :c)"
            ),
            {"c": SCRATCH_CODE},
        )
        conn.execute(
            text(
                "DELETE FROM exec.sim_fill f USING exec.sim_order o "
                "WHERE f.order_id = o.order_id AND o.portfolio_id IN "
                "(SELECT portfolio_id FROM risk.portfolio WHERE code = :c)"
            ),
            {"c": SCRATCH_CODE},
        )
        conn.execute(
            text(
                "DELETE FROM exec.sim_order WHERE portfolio_id IN "
                "(SELECT portfolio_id FROM risk.portfolio WHERE code = :c)"
            ),
            {"c": SCRATCH_CODE},
        )
        conn.execute(
            text(
                "DELETE FROM risk.position WHERE portfolio_id IN "
                "(SELECT portfolio_id FROM risk.portfolio WHERE code = :c)"
            ),
            {"c": SCRATCH_CODE},
        )
        conn.execute(text("DELETE FROM risk.portfolio WHERE code = :c"), {"c": SCRATCH_CODE})
        pid = int(
            conn.execute(
                text(
                    "INSERT INTO risk.portfolio (code, name, cash_vnd) "
                    "VALUES (:c, 'scratch reset ut', 1) RETURNING portfolio_id"
                ),
                {"c": SCRATCH_CODE},
            ).scalar_one()
        )
        repos.ensure_instrument(conn, "VIC", "HOSE", "EQUITY")
        ts = datetime(2026, 11, 16, 13, 4, tzinfo=HCM)
        user_oid = repos.insert_sim_order(
            conn,
            {
                "portfolio_id": pid,
                "symbol": "VIC",
                "side": "BUY",
                "qty": 200,
                "limit_px": None,
                "participation": 0.1,
                "decision_ts": ts,
                "arrival_ts": ts,
                "status": "FILLED",
                "pretrade": json.dumps({"overall": "PASS"}),
                "tca": None,
                "run_id": "TEST-RESET-USER",
                "research_mode": False,
                "gate_overall": "PASS",
                "reserve_cash_vnd": Decimal("0"),
                "reserve_qty": None,
            },
        )
        repos.insert_sim_fill(
            conn,
            {
                "order_id": user_oid,
                "ts": ts,
                "px": Decimal("248100"),
                "qty": 200,
                "fee_vnd": Decimal("100"),
            },
        )
        research_oid = repos.insert_sim_order(
            conn,
            {
                "portfolio_id": pid,
                "symbol": "VIC",
                "side": "BUY",
                "qty": 100,
                "limit_px": None,
                "participation": 0.1,
                "decision_ts": ts,
                "arrival_ts": ts,
                "status": "FILLED",
                "pretrade": json.dumps({"overall": "PASS"}),
                "tca": None,
                "run_id": "TEST-RESET-RESEARCH",
                "research_mode": True,
                "gate_overall": "PASS",
                "reserve_cash_vnd": None,
                "reserve_qty": None,
            },
        )
        repos.insert_portfolio_snapshot(
            conn,
            {
                "ts": ts,
                "portfolio_id": pid,
                "nav": Decimal("1"),
                "hhi": 0.0,
                "top1": 0.0,
                "top3": 0.0,
                "max_liq_days": None,
                "details": "{}",
            },
        )
        seq_before = int(
            conn.execute(text("SELECT last_value FROM exec.sim_order_order_id_seq")).scalar_one()
        )

    rc = reset_main(["--portfolio", SCRATCH_CODE, "--init", str(path)])
    assert rc == 3
    with eng.connect() as conn:
        assert repos.load_sim_order(conn, user_oid) is not None

    rc = reset_main(["--portfolio", SCRATCH_CODE, "--init", str(path), "--yes"])
    assert rc == 0
    with eng.connect() as conn:
        assert repos.load_sim_order(conn, user_oid) is None
        assert repos.load_sim_order(conn, research_oid) is not None
        cash = conn.execute(
            text("SELECT cash_vnd FROM risk.portfolio WHERE portfolio_id = :p"),
            {"p": pid},
        ).scalar()
        assert Decimal(str(cash)) == Decimal("50000000000")
        seq_after = int(
            conn.execute(text("SELECT last_value FROM exec.sim_order_order_id_seq")).scalar_one()
        )
        assert seq_after >= seq_before
        assert seq_after >= research_oid
