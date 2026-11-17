"""--submit reuses the same risk.portfolio_id for portfolio_init.yaml code."""

from __future__ import annotations

from pathlib import Path

import pytest

from undercurrent.store import repositories as repos
from undercurrent.store.db import make_engine


def test_ensure_sim_portfolio_reuses_id() -> None:
    try:
        eng = make_engine()
        with eng.connect() as ping:
            ping.execute(__import__("sqlalchemy").text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"db unavailable: {exc}")

    path = Path("configs/portfolio_init.yaml")
    if not path.is_file():
        pytest.skip("portfolio_init.yaml missing")

    with eng.begin() as conn:
        pid1, code1 = repos.ensure_sim_portfolio(conn, path)
        pid2, code2 = repos.ensure_sim_portfolio(conn, path)
        assert code1 == code2 == "sim_default"
        assert pid1 == pid2
        assert isinstance(pid1, int)
