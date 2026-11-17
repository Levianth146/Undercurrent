"""FORMULAS §S4 — research batch_eval accuracy tables (CLI entry)."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from undercurrent.execution.tca import OPEN_LOOP_BIAS_NOTE

GateOverall = Literal["PASS", "WARN", "REJECT"]

PARTICIPATION_BUCKETS: tuple[tuple[str, float, float | None], ...] = (
    ("[0,1%)", 0.0, 0.01),
    ("[1,5%)", 0.01, 0.05),
    ("[5,10%)", 0.05, 0.10),
    ("[10,25%)", 0.10, 0.25),
    ("[25%,∞)", 0.25, None),
)

NOTIONAL_BUCKETS_BN: tuple[tuple[str, float, float | None], ...] = (
    ("[0.5,2)", 0.5, 2.0),
    ("[2,5)", 2.0, 5.0),
    ("[5,10)", 5.0, 10.0),
    ("[10,20]", 10.0, 20.0),  # closed on the right
)


@dataclass(frozen=True, slots=True)
class AccuracyRow:
    bucket: str
    gate_overall: str  # ALL | PASS | WARN | REJECT
    n: int
    mae: float | None
    bias: float | None
    coverage: float | None
    insufficient: bool


@dataclass(frozen=True, slots=True)
class SampleOrder:
    notional_vnd: float
    participation: float
    gate_overall: GateOverall
    is_bps: float
    i_lo: float
    i_hi: float


def log_uniform_notional(rng: random.Random, *, lo: float = 5e8, hi: float = 2e10) -> float:
    """Log-uniform on [lo, hi] VND."""
    return math.exp(rng.uniform(math.log(lo), math.log(hi)))


def participation_bucket(part: float) -> str:
    for name, a, b in PARTICIPATION_BUCKETS:
        if b is None:
            if part >= a:
                return name
        elif a <= part < b:
            return name
    return PARTICIPATION_BUCKETS[-1][0]


def notional_bucket_bn(notional_vnd: float) -> str:
    bn = notional_vnd / 1e9
    for name, a, b in NOTIONAL_BUCKETS_BN:
        if b is None:
            if bn >= a:
                return name
        elif name.endswith("]"):
            if a <= bn <= b:
                return name
        elif a <= bn < b:
            return name
    return NOTIONAL_BUCKETS_BN[-1][0]


def _cell_stats(
    rows: list[SampleOrder],
) -> tuple[int, float | None, float | None, float | None, bool]:
    n = len(rows)
    if n == 0:
        return 0, None, None, None, True
    errs = [r.is_bps - 0.5 * (r.i_lo + r.i_hi) for r in rows]
    mae = sum(abs(e) for e in errs) / n
    bias = sum(errs) / n
    cov = sum(1 for r in rows if r.i_lo <= r.is_bps <= r.i_hi) / n
    return n, mae, bias, cov, n < 20


def accuracy_table(
    samples: list[SampleOrder],
    *,
    by: Literal["participation", "notional"],
) -> list[AccuracyRow]:
    out: list[AccuracyRow] = []
    bucket_fn = participation_bucket if by == "participation" else notional_bucket_bn
    bucket_names = (
        [b[0] for b in PARTICIPATION_BUCKETS]
        if by == "participation"
        else [b[0] for b in NOTIONAL_BUCKETS_BN]
    )
    for bname in bucket_names:
        for gate in ("ALL", "PASS", "WARN", "REJECT"):
            subset = [
                s
                for s in samples
                if bucket_fn(s.participation if by == "participation" else s.notional_vnd)
                == bname
                and (gate == "ALL" or s.gate_overall == gate)
            ]
            n, mae, bias, cov, insuff = _cell_stats(subset)
            out.append(
                AccuracyRow(
                    bucket=bname,
                    gate_overall=gate,
                    n=n,
                    mae=mae,
                    bias=bias,
                    coverage=cov,
                    insufficient=insuff,
                )
            )
    return out


def table_hash(rows: list[AccuracyRow]) -> str:
    payload = [
        {
            "bucket": r.bucket,
            "gate": r.gate_overall,
            "n": r.n,
            "mae": r.mae,
            "bias": r.bias,
            "coverage": r.coverage,
            "insufficient": r.insufficient,
        }
        for r in rows
    ]
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def render_report(
    *,
    dates: list[str],
    primary: list[AccuracyRow],
    secondary: list[AccuracyRow],
    seed: int,
    n: int,
) -> str:
    preliminary = len(dates) < 5
    lines = [
        "# Batch TCA accuracy (FORMULAS §S4)",
        "",
        "Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.",
        "",
        f"dates={','.join(dates)} n={n} seed={seed}",
        f"PRELIMINARY={preliminary}",
        "",
        f"**Open-loop bias:** {OPEN_LOOP_BIAS_NOTE}",
        "",
        "## Primary (participation Q·P_ref/ADV20_vnd)",
        "",
    ]
    for r in primary:
        if r.gate_overall != "ALL":
            continue
        lines.append(
            f"- {r.bucket}: n={r.n} mae={r.mae} bias={r.bias} "
            f"coverage={r.coverage} insufficient={r.insufficient}"
        )
    lines += ["", "## Secondary (notional bn)", ""]
    for r in secondary:
        if r.gate_overall != "ALL":
            continue
        lines.append(
            f"- {r.bucket}: n={r.n} mae={r.mae} bias={r.bias} "
            f"coverage={r.coverage} insufficient={r.insufficient}"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="F007 research batch_eval (§S4)")
    p.add_argument("--dates", required=True, help="Comma-separated session dates")
    p.add_argument("--n", type=int, default=100)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--bronze-root", default="./bronze")
    p.add_argument("--out", default="reports/tca")
    args = p.parse_args(argv)
    dates = [d.strip() for d in args.dates.split(",") if d.strip()]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    # Smoke path: empty samples → PRELIMINARY tables (full REPLAY wiring is engine task)
    primary = accuracy_table([], by="participation")
    secondary = accuracy_table([], by="notional")
    md = render_report(
        dates=dates, primary=primary, secondary=secondary, seed=args.seed, n=args.n
    )
    (out / "batch_accuracy.md").write_text(md, encoding="utf-8")
    payload: dict[str, Any] = {
        "dates": dates,
        "n": args.n,
        "seed": args.seed,
        "primary_hash": table_hash(primary),
        "secondary_hash": table_hash(secondary),
        "open_loop_bias_note": OPEN_LOOP_BIAS_NOTE,
        "preliminary": len(dates) < 5,
    }
    (out / "batch_accuracy.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )
    print(md)


if __name__ == "__main__":
    main()
