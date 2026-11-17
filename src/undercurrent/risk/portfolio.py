"""Demo portfolio provider for F006 (replaceable by F007)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Protocol

import yaml
from pydantic import BaseModel, Field, ValidationError


class HoldingModel(BaseModel):
    symbol: str
    settled_qty: int
    unsettled_qty: int = 0


class PortfolioYaml(BaseModel):
    cash_vnd: Decimal
    holdings: list[HoldingModel] = Field(default_factory=list)
    restricted: list[str] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Holding:
    symbol: str
    settled_qty: int
    unsettled_qty: int


@dataclass(frozen=True, slots=True)
class PortfolioView:
    cash_vnd: Decimal
    holdings: tuple[Holding, ...] = ()
    restricted: frozenset[str] = field(default_factory=frozenset)

    def settled(self, symbol: str) -> int:
        for h in self.holdings:
            if h.symbol == symbol:
                return h.settled_qty
        return 0

    def qty(self, symbol: str) -> int:
        for h in self.holdings:
            if h.symbol == symbol:
                return h.settled_qty + h.unsettled_qty
        return 0


class PortfolioProvider(Protocol):
    def get(self) -> PortfolioView | None:
        """Return portfolio or None if source absent."""
        ...


class YamlDemoPortfolioProvider:
    """Load demo holdings YAML from configs/. Missing file → None; bad YAML → raise."""

    def __init__(self, path: Path | str | None) -> None:
        self.path = Path(path) if path is not None else None

    def get(self) -> PortfolioView | None:
        if self.path is None or not self.path.exists():
            return None
        raw = yaml.safe_load(self.path.read_text(encoding="utf-8"))
        try:
            model = PortfolioYaml.model_validate(raw)
        except ValidationError as e:
            msg = f"invalid portfolio config {self.path}: {e}"
            raise ValueError(msg) from e
        holdings = tuple(
            Holding(symbol=h.symbol, settled_qty=h.settled_qty, unsettled_qty=h.unsettled_qty)
            for h in model.holdings
        )
        return PortfolioView(
            cash_vnd=model.cash_vnd,
            holdings=holdings,
            restricted=frozenset(model.restricted),
        )
