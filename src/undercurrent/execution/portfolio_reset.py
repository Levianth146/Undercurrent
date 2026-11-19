"""Reset a simulated portfolio to portfolio_init.yaml seed (F007).

Deletes NON-research sim orders/fills and portfolio snapshots; re-seeds
cash/holdings. Never touches research_mode rows.

Guards:
- ``sim_default`` / destinational-dev DB ``undercurrent`` require
  ``--i-am-levianth`` (owner only). Agents/tests must use a scratch portfolio.
- For ``sim_default`` with ``--yes``, also require an interactive confirmation
  read from ``/dev/tty``: the user must type the portfolio code ``sim_default``.
  No TTY (agents, CI, piped stdin) → exit 3.
- Never rewinds ``exec.sim_order_order_id_seq`` (may bump it up to MAX(order_id)
  to repair an accidental setval rewind).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, TextIO

from undercurrent.store import repositories as repos
from undercurrent.store.db import make_engine

OWNER_FLAG = "--i-am-levianth"
SIM_DEFAULT_CODE = "sim_default"


def confirm_sim_default_via_tty(
    *,
    tty_in: TextIO | None = None,
    tty_out: TextIO | None = None,
) -> bool:
    """Prompt on /dev/tty for the literal portfolio code ``sim_default``.

    Returns False when no TTY is available or the typed line does not match.
    """
    close_in = False
    close_out = False
    try:
        if tty_in is None:
            tty_in = open("/dev/tty", encoding="utf-8")  # noqa: SIM115
            close_in = True
        if tty_out is None:
            tty_out = open("/dev/tty", "w", encoding="utf-8")  # noqa: SIM115
            close_out = True
        tty_out.write(
            f'Type portfolio code "{SIM_DEFAULT_CODE}" to confirm destructive reset: '
        )
        tty_out.flush()
        line = tty_in.readline()
        if not line:
            return False
        return line.strip() == SIM_DEFAULT_CODE
    except OSError:
        return False
    finally:
        if close_in and tty_in is not None:
            tty_in.close()
        if close_out and tty_out is not None:
            tty_out.close()


def reset(
    *,
    portfolio: str,
    init_path: Path,
    yes: bool,
    i_am_levianth: bool = False,
) -> dict[str, Any]:
    eng = make_engine()
    with eng.begin() as conn:
        return repos.reset_sim_portfolio(
            conn,
            portfolio_name=portfolio,
            init_path=init_path,
            yes=yes,
            i_am_levianth=i_am_levianth,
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
        OWNER_FLAG,
        action="store_true",
        dest="i_am_levianth",
        help=(
            "Owner flag required to reset code=sim_default or destinational-dev DB. "
            "For sim_default --yes, also type the code on /dev/tty."
        ),
    )
    args = p.parse_args(argv)
    init_path = Path(args.init)
    if not init_path.is_file():
        print(f"init file not found: {init_path}", file=sys.stderr)
        return 2

    # Resolve code early for TTY gate (before apply).
    portfolio_arg = str(args.portfolio).strip()
    if args.yes and portfolio_arg == SIM_DEFAULT_CODE:
        if not args.i_am_levianth:
            print(
                f"refusing to reset {SIM_DEFAULT_CODE} without {OWNER_FLAG}",
                file=sys.stderr,
            )
            return 1
        if not confirm_sim_default_via_tty():
            print(
                f"refusing: no TTY or confirmation != {SIM_DEFAULT_CODE!r} "
                "(agents/CI cannot reset sim_default)",
                file=sys.stderr,
            )
            return 3

    try:
        counts = reset(
            portfolio=args.portfolio,
            init_path=init_path,
            yes=args.yes,
            i_am_levianth=bool(args.i_am_levianth),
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
