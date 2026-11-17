"""Reset a simulated portfolio to portfolio_init.yaml seed (F007).

Deletes NON-research sim orders/fills and portfolio snapshots; re-seeds
cash/holdings. Never touches research_mode rows.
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
) -> dict[str, Any]:
    eng = make_engine()
    with eng.begin() as conn:
        return repos.reset_sim_portfolio(
            conn,
            portfolio_name=portfolio,
            init_path=init_path,
            yes=yes,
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
    args = p.parse_args(argv)
    init_path = Path(args.init)
    if not init_path.is_file():
        print(f"init file not found: {init_path}", file=sys.stderr)
        return 2
    try:
        counts = reset(portfolio=args.portfolio, init_path=init_path, yes=args.yes)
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
