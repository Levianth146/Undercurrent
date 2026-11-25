"""Simulated / demo portfolio providers for F006–F007 (FORMULAS §S1b / §R)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

import yaml
from pydantic import BaseModel, Field, ValidationError

from undercurrent.market_rules import settle_date
from undercurrent.risk.concentration import hhi, nav, top_k, weights
from undercurrent.risk.liquidity import liquidity_days


class HoldingModel(BaseModel):
    symbol: str
    settled_qty: int
    unsettled_qty: int = 0


class PortfolioYaml(BaseModel):
    code: str = "sim_default"
    name: str = "Simulated demo portfolio"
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
    open_buy_reserves_vnd: Decimal = Decimal(0)
    open_sell_reserves: dict[str, int] = field(default_factory=dict)
    unsettled_cash_vnd: Decimal = Decimal(0)  # SELL proceeds pending T+2
    # Remaining qty on WORKING BUY orders by symbol (FORMULAS §C6 weight)
    open_buy_qty: dict[str, int] = field(default_factory=dict)

    @property
    def available_cash(self) -> Decimal:
        """FORMULAS §S1b — settled cash − Σ open BUY reserves (not unsettled proceeds)."""
        return self.cash_vnd - self.open_buy_reserves_vnd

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

    def working_buy_qty(self, symbol: str) -> int:
        """FORMULAS §C6 — open WORKING BUY remaining shares for symbol."""
        return int(self.open_buy_qty.get(symbol, 0) or self.open_buy_qty.get(symbol.upper(), 0))

    def sellable(self, symbol: str) -> int:
        """FORMULAS §S1b — settled − Σ open SELL reserves."""
        reserved = int(self.open_sell_reserves.get(symbol, 0))
        return max(0, self.settled(symbol) - reserved)


class PortfolioProvider(Protocol):
    def get(self) -> PortfolioView | None:
        """Return portfolio or None if source absent."""
        ...


def _view_from_yaml(model: PortfolioYaml) -> PortfolioView:
    holdings = tuple(
        Holding(symbol=h.symbol, settled_qty=h.settled_qty, unsettled_qty=h.unsettled_qty)
        for h in model.holdings
    )
    return PortfolioView(
        cash_vnd=model.cash_vnd,
        holdings=holdings,
        restricted=frozenset(model.restricted),
    )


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
        return _view_from_yaml(model)


@dataclass
class _MutableHolding:
    symbol: str
    settled_qty: int
    unsettled_qty: int


@dataclass
class _PendingLot:
    """T+2 lot: BUY qty unsettled→settled; SELL cash proceeds unsettled→cash."""

    key: int
    symbol: str
    side: str  # BUY | SELL
    qty: int
    cash_proceeds: Decimal
    trade_date: date
    settle_on: date


_DEFAULT_INIT = Path("configs") / "portfolio_init.yaml"


class SimPortfolioProvider:
    """In-memory simulated portfolio with reserves + T+2 lots (FORMULAS §S1b)."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else _DEFAULT_INIT
        self.cash_vnd = Decimal(0)
        self.unsettled_cash_vnd = Decimal(0)
        self._holdings: dict[str, _MutableHolding] = {}
        self.restricted: frozenset[str] = frozenset()
        self._buy_reserves: dict[int, Decimal] = {}
        self._buy_qty_reserves: dict[int, tuple[str, int]] = {}
        self._sell_reserves: dict[int, tuple[str, int]] = {}
        self._pending: list[_PendingLot] = []
        self._pending_seq = 0
        self._loaded = False

    def load(self) -> None:
        if self.path is None or not self.path.exists():
            self._loaded = False
            return
        raw = yaml.safe_load(self.path.read_text(encoding="utf-8"))
        try:
            model = PortfolioYaml.model_validate(raw)
        except ValidationError as e:
            msg = f"invalid portfolio config {self.path}: {e}"
            raise ValueError(msg) from e
        self.cash_vnd = model.cash_vnd
        self.unsettled_cash_vnd = Decimal(0)
        self._holdings = {
            h.symbol: _MutableHolding(h.symbol, h.settled_qty, h.unsettled_qty)
            for h in model.holdings
        }
        self.restricted = frozenset(model.restricted)
        self._buy_reserves.clear()
        self._buy_qty_reserves.clear()
        self._sell_reserves.clear()
        self._pending.clear()
        self._pending_seq = 0
        self._loaded = True

    def load_from_view(self, view: PortfolioView) -> None:
        """Hydrate mutable state from a ledger PortfolioView (no YAML re-read)."""
        self.cash_vnd = view.cash_vnd
        self.unsettled_cash_vnd = view.unsettled_cash_vnd
        self._holdings = {
            h.symbol: _MutableHolding(h.symbol, h.settled_qty, h.unsettled_qty)
            for h in view.holdings
        }
        self.restricted = view.restricted
        self._buy_reserves.clear()
        self._buy_qty_reserves.clear()
        self._sell_reserves.clear()
        # Collapse open reserves into synthetic keys for further sim
        if view.open_buy_reserves_vnd > 0:
            self._buy_reserves[-1] = view.open_buy_reserves_vnd
        for i, (sym, qty) in enumerate(view.open_buy_qty.items()):
            if qty > 0:
                self._buy_qty_reserves[-(i + 1)] = (sym, int(qty))
        for i, (sym, qty) in enumerate(view.open_sell_reserves.items()):
            self._sell_reserves[-(i + 2)] = (sym, qty)
        self._pending.clear()
        self._pending_seq = 0
        self._loaded = True

    def get(self) -> PortfolioView | None:
        if not self._loaded:
            self.load()
        if not self._loaded:
            return None
        sell_open: dict[str, int] = {}
        for _oid, (sym, qty) in self._sell_reserves.items():
            sell_open[sym] = sell_open.get(sym, 0) + qty
        buy_qty: dict[str, int] = {}
        for _oid, (sym, qty) in self._buy_qty_reserves.items():
            buy_qty[sym] = buy_qty.get(sym, 0) + int(qty)
        holdings = tuple(
            Holding(h.symbol, h.settled_qty, h.unsettled_qty) for h in self._holdings.values()
        )
        return PortfolioView(
            cash_vnd=self.cash_vnd,
            holdings=holdings,
            restricted=self.restricted,
            open_buy_reserves_vnd=sum(self._buy_reserves.values(), Decimal(0)),
            open_sell_reserves=sell_open,
            unsettled_cash_vnd=self.unsettled_cash_vnd,
            open_buy_qty=buy_qty,
        )

    def reserve_buy(self, order_id: int, vnd: Decimal, *, symbol: str = "", qty: int = 0) -> None:
        self._buy_reserves[order_id] = Decimal(vnd)
        if symbol and qty > 0:
            self._buy_qty_reserves[order_id] = (symbol, int(qty))

    def reserve_sell(self, order_id: int, symbol: str, qty: int) -> None:
        self._sell_reserves[order_id] = (symbol, int(qty))

    def set_buy_reserve(self, order_id: int, vnd: Decimal) -> None:
        if order_id in self._buy_reserves:
            self._buy_reserves[order_id] = Decimal(vnd)

    def set_sell_reserve(self, order_id: int, qty: int) -> None:
        if order_id in self._sell_reserves:
            sym, _ = self._sell_reserves[order_id]
            self._sell_reserves[order_id] = (sym, int(qty))

    def release(self, order_id: int) -> None:
        self._buy_reserves.pop(order_id, None)
        self._buy_qty_reserves.pop(order_id, None)
        self._sell_reserves.pop(order_id, None)

    def on_fill_buy(
        self,
        *,
        order_id: int,
        symbol: str,
        qty: int,
        notional: Decimal,
        fee: Decimal,
        reserve_remaining: Decimal,
        trade_ts: datetime | None = None,
    ) -> None:
        self.cash_vnd -= notional + fee
        h = self._holdings.get(symbol) or _MutableHolding(symbol, 0, 0)
        h.unsettled_qty += qty
        self._holdings[symbol] = h
        self.set_buy_reserve(order_id, reserve_remaining)
        td = trade_ts.date() if trade_ts is not None else date.min
        if trade_ts is not None and trade_ts.tzinfo is not None:
            from undercurrent.common.clock import session_date_of

            td = session_date_of(trade_ts)
        self._pending_seq += 1
        self._pending.append(
            _PendingLot(
                key=self._pending_seq,
                symbol=symbol,
                side="BUY",
                qty=qty,
                cash_proceeds=Decimal(0),
                trade_date=td,
                settle_on=settle_date(td) if td != date.min else date.max,
            )
        )

    def on_fill_sell(
        self,
        *,
        order_id: int,
        symbol: str,
        qty: int,
        notional: Decimal,
        fee_and_tax: Decimal,
        reserve_remaining: int,
        trade_ts: datetime | None = None,
    ) -> None:
        proceeds = notional - fee_and_tax
        h = self._holdings.get(symbol) or _MutableHolding(symbol, 0, 0)
        from_settled = min(h.settled_qty, qty)
        h.settled_qty -= from_settled
        rem = qty - from_settled
        h.unsettled_qty = max(0, h.unsettled_qty - rem)
        self._holdings[symbol] = h
        self.set_sell_reserve(order_id, reserve_remaining)
        td = date.min
        if trade_ts is not None:
            from undercurrent.common.clock import session_date_of

            td = session_date_of(trade_ts) if trade_ts.tzinfo else trade_ts.date()
        if trade_ts is None:
            # Legacy path (no trade clock): credit cash immediately
            self.cash_vnd += proceeds
            return
        self.unsettled_cash_vnd += proceeds
        self._pending_seq += 1
        self._pending.append(
            _PendingLot(
                key=self._pending_seq,
                symbol=symbol,
                side="SELL",
                qty=qty,
                cash_proceeds=proceeds,
                trade_date=td,
                settle_on=settle_date(td),
            )
        )

    def settle_as_of(self, as_of: date) -> None:
        """FORMULAS §S1b — settle lots with settle_date ≤ as_of (opening of as_of)."""
        remain: list[_PendingLot] = []
        for lot in self._pending:
            if lot.settle_on <= as_of:
                if lot.side == "BUY":
                    h = self._holdings.get(lot.symbol)
                    if h is not None:
                        move = min(lot.qty, h.unsettled_qty)
                        h.unsettled_qty -= move
                        h.settled_qty += move
                else:
                    self.cash_vnd += lot.cash_proceeds
                    self.unsettled_cash_vnd = max(
                        Decimal(0), self.unsettled_cash_vnd - lot.cash_proceeds
                    )
            else:
                remain.append(lot)
        self._pending = remain

    def settle_t2(self, as_of: object) -> None:
        """Settle all lots due on/before as_of (date or datetime)."""
        if isinstance(as_of, datetime):
            from undercurrent.common.clock import session_date_of

            d = session_date_of(as_of) if as_of.tzinfo else as_of.date()
        elif isinstance(as_of, date):
            d = as_of
        else:
            d = date.max
        self.settle_as_of(d)

    def settle_lot(self, *, symbol: str, qty: int, trade_date: date, as_of: date) -> None:
        if settle_date(trade_date) <= as_of:
            h = self._holdings.get(symbol)
            if h is None:
                return
            move = min(qty, h.unsettled_qty)
            h.unsettled_qty -= move
            h.settled_qty += move

    def mark(
        self,
        ts: datetime,
        prices: dict[str, Decimal],
        *,
        adv20_vnd: dict[str, Decimal] | None = None,
        rho: float = 0.10,
        portfolio_id: int | str = 0,
    ) -> dict[str, Any]:
        """Minute mark → NAV / HHI / Top1 / Top3 / max LD snapshot payload."""
        view = self.get()
        if view is None:
            return {
                "ts": ts,
                "portfolio_id": portfolio_id,
                "nav": 0,
                "hhi": 0.0,
                "top1": 0.0,
                "top3": 0.0,
                "max_liq_days": None,
                "details": "{}",
            }
        pos_vnd: dict[str, Decimal] = {}
        ld_vals: list[float] = []
        for h in view.holdings:
            px = prices.get(h.symbol)
            if px is None:
                continue
            qty = h.settled_qty + h.unsettled_qty
            pos_vnd[h.symbol] = Decimal(qty) * px
            adv = (adv20_vnd or {}).get(h.symbol, Decimal(0))
            ld = liquidity_days(qty=qty, price=px, rho=rho, adv20_vnd=adv)
            if ld is not None:
                ld_vals.append(ld)
        cash_for_nav = view.cash_vnd + view.unsettled_cash_vnd
        w = weights(cash_for_nav, pos_vnd)
        n = nav(cash_for_nav, pos_vnd)
        return {
            "ts": ts,
            "portfolio_id": portfolio_id,
            "nav": float(n),
            "hhi": hhi(w),
            "top1": top_k(w, 1),
            "top3": top_k(w, 3),
            "max_liq_days": max(ld_vals) if ld_vals else None,
            "details": json.dumps(
                {"weights": w, "positions_vnd": {k: float(v) for k, v in pos_vnd.items()}}
            ),
        }
