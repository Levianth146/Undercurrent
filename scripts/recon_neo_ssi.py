#!/usr/bin/env python3
"""One-off NEO ↔ SSI daily reconciliation (read-only; writes only under reports/).

Three NEO readings are compared with SSI ``ref.daily_bar``, per equity and session:

- ``bar``  Σ of 60 s ``analytics.bar`` flows, close = last bar ``last_px``. Bars cover
  continuous trading only (no ATO, ATC, put-through), so totals are expected to differ.
- ``atc``  NEO running totals on the last frame received before 14:45 (through ATC).
- ``eod``  NEO running totals on the last frame received before 15:30 (adds what NEO
  published after 14:45, e.g. put-through).

``atc`` and ``eod`` are there to attribute the ``bar`` deviation. Foreign net: ``bar``
is shares × last price (FORMULAS §0.4a); ``atc``/``eod`` use NEO's own value fields.

The DB session is read-only. Nothing is written to the DB or to the lock file.

    uv run python scripts/recon_neo_ssi.py
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
from typing import Any

from sqlalchemy import text

from undercurrent.engine.run_id import config_hash
from undercurrent.store.db import make_engine

DATES = [f"2026-11-{d}" for d in (16, 17, 18, 19, 20, 23, 25, 26, 27, 30)]
FIELDS = ("close", "volume", "value", "foreign_net")
SOURCES = ("bar", "atc", "eod")
CUTOFF = {"atc": "14:45:00", "eod": "15:30:00"}
# Proposed tolerance per field first, then a tighter and a looser one for sensitivity.
# close/volume/value: relative to SSI. foreign_net: |NEO − SSI| / SSI day value, because
# net flow is often near zero and a ratio to itself is unstable.
TOLERANCES: dict[str, tuple[float, float, float]] = {
    "close": (0.0005, 0.0, 0.005),
    "volume": (0.005, 0.001, 0.05),
    "value": (0.005, 0.001, 0.05),
    "foreign_net": (0.01, 0.001, 0.05),
}

BAR_SQL = text(
    """
    SELECT b.symbol,
           (array_agg(b.last_px ORDER BY b.bar_end DESC)
              FILTER (WHERE b.last_px IS NOT NULL))[1] AS close,
           sum(b.vol) AS volume, sum(b.val) AS value,
           sum(b.f_buy_val) - sum(b.f_sell_val) AS foreign_net
    FROM analytics.bar b JOIN ref.instrument i USING (symbol)
    WHERE b.session_date = CAST(:d AS date) AND b.bar_sec = 60
      AND b.config_hash = :cfg AND i.instrument_type = 'EQUITY'
    GROUP BY b.symbol
    """
)
QUOTE_SQL = text(
    """
    SELECT DISTINCT ON (symbol) symbol, last_px AS close, cum_vol AS volume,
           cum_val AS value
    FROM mkt.quote_snapshot
    WHERE session_date = CAST(:d AS date) AND provider = 'NEO'
      AND (recv_ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::time < CAST(:cut AS time)
      AND cum_vol IS NOT NULL
    ORDER BY symbol, exchange_ts DESC, cum_vol DESC
    """
)
FOREIGN_SQL = text(
    """
    SELECT DISTINCT ON (symbol) symbol, cum_buy_val - cum_sell_val AS foreign_net
    FROM flow.foreign_snapshot
    WHERE session_date = CAST(:d AS date) AND provider = 'NEO'
      AND (recv_ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::time < CAST(:cut AS time)
      AND cum_buy_val IS NOT NULL AND cum_sell_val IS NOT NULL
    ORDER BY symbol, exchange_ts DESC
    """
)
SSI_SQL = text(
    """
    SELECT d.symbol, d.close_px AS close, d.volume, d.value_vnd AS value,
           d.foreign_net_val AS foreign_net
    FROM ref.daily_bar d JOIN ref.instrument i USING (symbol)
    WHERE d.session_date = CAST(:d AS date) AND d.provider = 'SSI'
      AND i.instrument_type = 'EQUITY'
    """
)
UNIVERSE_SQL = text(
    "SELECT symbol FROM ref.instrument WHERE instrument_type = 'EQUITY' "
    "AND in_universe ORDER BY symbol"
)


def _num(v: Any) -> float | None:
    return None if v is None else float(v)


def _pct(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    ys = sorted(xs)
    k = (len(ys) - 1) * p
    f, c = math.floor(k), math.ceil(k)
    return ys[f] if f == c else ys[f] * (c - k) + ys[c] * (k - f)


def load(cfg: str) -> list[dict[str, Any]]:
    """One row per (session, symbol, source, field). Missing sides stay None."""
    out: list[dict[str, Any]] = []
    with make_engine().connect() as conn:
        conn.execute(text("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"))
        conn.commit()
        universe = [str(r[0]) for r in conn.execute(UNIVERSE_SQL)]
        for d in DATES:
            def rows(sql: Any, day: str = d, **kw: Any) -> dict[str, dict[str, Any]]:
                res = conn.execute(sql, {"d": day, **kw}).mappings()
                return {str(r["symbol"]): dict(r) for r in res}

            ssi = rows(SSI_SQL)
            neo = {"bar": rows(BAR_SQL, cfg=cfg)}
            for src, cut in CUTOFF.items():
                quotes = rows(QUOTE_SQL, cut=cut)
                foreign = rows(FOREIGN_SQL, cut=cut)
                neo[src] = {
                    s: {**q, "foreign_net": foreign.get(s, {}).get("foreign_net")}
                    for s, q in quotes.items()
                }
            for sym in universe:
                ref = ssi.get(sym, {})
                for src in SOURCES:
                    got = neo[src].get(sym, {})
                    for field in FIELDS:
                        n, s = _num(got.get(field)), _num(ref.get(field))
                        dev: float | None = None
                        if n is not None and s is not None:
                            base = _num(ref.get("value")) if field == "foreign_net" else s
                            if base:
                                dev = (n - s) / abs(base)
                        out.append(
                            {
                                "session_date": d,
                                "symbol": sym,
                                "source": src,
                                "field": field,
                                "neo": n,
                                "ssi": s,
                                "dev": dev,
                            }
                        )
    return out


def _fmt(v: float | None) -> str:
    return "CHƯA CÓ" if v is None else f"{100 * v:.4f}%"


def summary_table(rows: list[dict[str, Any]], dates: list[str]) -> list[str]:
    lines = [
        "| NEO | trường | cặp so được / thiếu | khớp tuyệt đối | khớp ≤ dung sai đề xuất "
        "| ≤ chặt | ≤ lỏng | median |dev| | p95 |dev| | median dev (có dấu) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for src in SOURCES:
        for field in FIELDS:
            cell = [
                r
                for r in rows
                if r["source"] == src and r["field"] == field and r["session_date"] in dates
            ]
            devs = [r["dev"] for r in cell if r["dev"] is not None]
            n = len(devs)

            def share(tol: float, devs: list[float] = devs, n: int = n) -> str:
                if not n:
                    return "CHƯA CÓ"
                k = sum(1 for x in devs if abs(x) <= tol + 1e-12)
                return f"{100 * k / n:.1f}% ({k}/{n})"

            main, tight, loose = TOLERANCES[field]
            abs_devs = [abs(x) for x in devs]
            lines.append(
                f"| {src} | {field} | {n} / {len(cell) - n} | {share(0.0)} "
                f"| {share(main)} [{100 * main:g}%] | {share(tight)} [{100 * tight:g}%] "
                f"| {share(loose)} [{100 * loose:g}%] | {_fmt(_pct(abs_devs, 0.5))} "
                f"| {_fmt(_pct(abs_devs, 0.95))} | {_fmt(_pct(devs, 0.5))} |"
            )
    return lines


def per_session_table(rows: list[dict[str, Any]], source: str) -> list[str]:
    lines = [
        f"| phiên (NEO={source}) | " + " | ".join(FIELDS) + " |",
        "|---|" + "---|" * len(FIELDS),
    ]
    for d in DATES:
        cells = []
        for field in FIELDS:
            devs = [
                r["dev"]
                for r in rows
                if r["source"] == source
                and r["field"] == field
                and r["session_date"] == d
                and r["dev"] is not None
            ]
            k = sum(1 for x in devs if abs(x) <= TOLERANCES[field][0] + 1e-12)
            cells.append(f"{k}/{len(devs)}" if devs else "CHƯA CÓ")
        lines.append(f"| {d} | " + " | ".join(cells) + " |")
    return lines


def mismatches(rows: list[dict[str, Any]], source: str, field: str, top: int) -> list[str]:
    bad = [
        r
        for r in rows
        if r["source"] == source
        and r["field"] == field
        and r["dev"] is not None
        and abs(r["dev"]) > TOLERANCES[field][0] + 1e-12
    ]
    bad.sort(key=lambda r: -abs(r["dev"]))
    lines = [f"### {source} / {field}: {len(bad)} cặp ngoài dung sai (tối đa {top} dòng)", ""]
    for r in bad[:top]:
        lines.append(
            f"- {r['session_date']} {r['symbol']}: NEO {r['neo']:,.2f} · SSI {r['ssi']:,.2f} "
            f"· dev {_fmt(r['dev'])}"
        )
    return [*lines, ""]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--out-dir", default="reports/essay")
    args = p.parse_args(argv)
    cfg = config_hash(Path("configs/analytics.yaml"), Path("configs/market_rules.yaml"))
    rows = load(cfg)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "recon_neo_ssi.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    missing = sorted(
        {
            (r["session_date"], r["symbol"])
            for r in rows
            if r["field"] == "close" and r["source"] == "bar" and r["ssi"] is None
        }
    )
    md = [
        "# Đối soát NEO ↔ SSI",
        "",
        f"config_hash `{cfg[:12]}`; {len(DATES)} phiên; cổ phiếu trong universe.",
        "",
        "## Tổng hợp 10 phiên",
        "",
        *summary_table(rows, DATES),
        "",
        "## Số mã khớp trong dung sai đề xuất, theo phiên",
        "",
        *per_session_table(rows, "bar"),
        "",
        *per_session_table(rows, "atc"),
        "",
        *per_session_table(rows, "eod"),
        "",
        f"## Cặp (phiên, mã) không có dòng SSI: {len(missing)}",
        "",
        ", ".join(f"{d} {s}" for d, s in missing) or "không có",
        "",
        "## Ngoài dung sai",
        "",
    ]
    for src in SOURCES:
        for field in FIELDS:
            md += mismatches(rows, src, field, 12)
    (out / "recon_neo_ssi.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:70]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
