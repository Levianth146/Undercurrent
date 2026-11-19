"""Reset a simulated portfolio to portfolio_init.yaml seed (F007).

Deletes NON-research sim orders/fills and portfolio snapshots; re-seeds
cash/holdings. Never touches research_mode rows.

Guards:
- ``sim_default`` requires ``--i-am-nam`` (owner only). Agents/tests must use a
  scratch portfolio they created for the task.
- Never rewinds ``exec.sim_order_order_id_seq`` (may bump it up to MAX(order_id)
  to repair an accidental setval rewind).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from undercurrent.store import repositories as repos
from undercurrent.store.db import make_engine


def reset(
    *,
    portfolio: str,
    init_path: Path,
    yes: bool,
    i_am_nam: bool = False,
) -> dict[str, Any]:
    eng = make_engine()
    with eng.begin() as conn:
        return repos.reset_sim_portfolio(
            conn,
            portfolio_name=portfolio,
            init_path=init_path,
            yes=yes,
            i_am_nam=i_am_nam,
        )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="undercurrent-portfolio-reset",
        description=(
            "Delete NON-research sim orders/fills/snapshots for a portfolio "
            "and re-seed cash/holdings from portfolio_init.yaml."
        ),
    )
    p.add_argument(
        "--portfolio",
        required=True,
        help="risk.portfolio code or name (e.g. sim_default)",
    )
    p.add_argument(
        "--init",
        default=str(Path("configs") / "portfolio_init.yaml"),
        help="YAML seed path (default: configs/ + portfolio_init.yaml)",
    )
    p.add_argument(
        "--yes",
        action="store_true",
        help="Apply the reset (without this flag: print counts and refuse)",
    )
    p.add_argument(
        "--i-am-nam",
        action="store_true",
        dest="i_am_nam",
        help="Required to reset code=sim_default (owner only; agents must not use)",
    )
    args = p.parse_args(argv)
    init_path = Path(args.init)
    if not init_path.is_file():
        print(f"init file not found: {init_path}", file=sys.stderr)
        return 2
    try:
        counts = reset(
            portfolio=args.portfolio,
            init_path=init_path,
            yes=args.yes,
            i_am_nam=bool(args.i_am_nam),
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(
        f"portfolio_id={counts['portfolio_id']} code={counts['code']} "
        f"orders={counts['orders']} fills={counts['fills']} "
        f"snapshots={counts['snapshots']} "
        f"research_kept={counts['research_orders_kept']} "
        f"applied={counts['applied']}"
    )
    if not args.yes:
        print("refused: pass --yes to apply", file=sys.stderr)
        return 3
    from datetime import UTC, datetime

    from sqlalchemy import text as _text

    from undercurrent.cycle.runner import dirty_hint_message
    from undercurrent.ops.audit import write_audit
    from undercurrent.ops.stage_run import mark_engine_dirty_from
    from undercurrent.store.db import make_engine as _make_engine

    # Ledger reset dirties all engine stages from the earliest tracked date.
    try:
        eng2 = _make_engine()
        with eng2.begin() as conn:
            before = {
                "orders": counts["orders"],
                "fills": counts["fills"],
                "snapshots": counts["snapshots"],
                "research_orders_kept": counts["research_orders_kept"],
            }
            after = {
                "orders": 0,
                "fills": 0,
                "snapshots": 0,
                "research_orders_kept": counts["research_orders_kept"],
                "cash_vnd": "reseeded",
                "applied": True,
            }
            write_audit(
                conn,
                action="PORTFOLIO_RESET",
                entity="portfolio",
                entity_id=str(counts["portfolio_id"]),
                before_state=before,
                after_state=after,
            )
            row_min = conn.execute(
                _text("SELECT MIN(session_date) FROM ops.stage_run WHERE stage='engine'")
            ).scalar()
            row_max = conn.execute(
                _text("SELECT MAX(session_date) FROM ops.stage_run WHERE stage='engine'")
            ).scalar()
            d0 = row_min if row_min is not None else datetime.now(UTC).date()
            latest = row_max if row_max is not None else d0
            mark_engine_dirty_from(conn, from_date=d0)
        print(dirty_hint_message(from_date=d0, latest=latest))
    except Exception as exc:  # noqa: BLE001
        print(f"dirty_hint warning: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
