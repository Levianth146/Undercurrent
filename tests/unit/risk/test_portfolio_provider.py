from pathlib import Path

import pytest

from undercurrent.risk.portfolio import YamlDemoPortfolioProvider


def test_demo_loads() -> None:
    root = Path(__file__).resolve().parents[3]
    p = YamlDemoPortfolioProvider(root / "configs" / "portfolio_demo.yaml")
    v = p.get()
    assert v is not None
    assert v.cash_vnd > 0


def test_absent_returns_none(tmp_path: Path) -> None:
    p = YamlDemoPortfolioProvider(tmp_path / "missing.yaml")
    assert p.get() is None


def test_invalid_yaml_fails_fast(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("cash_vnd: not_a_number\n", encoding="utf-8")
    with pytest.raises(ValueError):
        YamlDemoPortfolioProvider(bad).get()
