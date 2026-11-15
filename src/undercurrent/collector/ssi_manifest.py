"""Coverage manifest for SSI daily backfill — merge after successful bronze append."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from undercurrent.common.clock import HCM, now_hcm


@dataclass(frozen=True)
class DateRange:
    start: date
    end: date

    def to_dict(self) -> dict[str, str]:
        return {"from": self.start.isoformat(), "to": self.end.isoformat()}

    @staticmethod
    def from_dict(d: dict[str, Any]) -> DateRange:
        return DateRange(date.fromisoformat(str(d["from"])), date.fromisoformat(str(d["to"])))


class CoverageManifest:
    def __init__(self) -> None:
        self.version = 1
        self.updated_at: datetime | None = None
        self.symbols: dict[str, list[DateRange]] = {}

    @classmethod
    def load(cls, path: Path) -> CoverageManifest:
        m = cls()
        if not path.is_file():
            return m
        raw = json.loads(path.read_text(encoding="utf-8"))
        m.version = int(raw.get("version", 1))
        m.symbols = {
            sym: [DateRange.from_dict(r) for r in ranges]
            for sym, ranges in (raw.get("symbols") or {}).items()
        }
        ua = raw.get("updated_at")
        if ua:
            m.updated_at = datetime.fromisoformat(str(ua))
        return m

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.updated_at = now_hcm()
        payload = {
            "version": self.version,
            "updated_at": self.updated_at.astimezone(HCM).isoformat(),
            "symbols": {
                sym: [r.to_dict() for r in merge_ranges(ranges)]
                for sym, ranges in sorted(self.symbols.items())
            },
        }
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    def add_coverage(self, symbol: str, start: date, end: date) -> None:
        self.symbols.setdefault(symbol, []).append(DateRange(start, end))
        self.symbols[symbol] = merge_ranges(self.symbols[symbol])

    def covered_ranges(self, symbol: str) -> list[DateRange]:
        return list(self.symbols.get(symbol, []))


def merge_ranges(ranges: list[DateRange]) -> list[DateRange]:
    if not ranges:
        return []
    ordered = sorted(ranges, key=lambda r: (r.start, r.end))
    out: list[DateRange] = [ordered[0]]
    for r in ordered[1:]:
        last = out[-1]
        # merge if overlapping or adjacent (calendar days)
        if r.start.toordinal() <= last.end.toordinal() + 1:
            out[-1] = DateRange(last.start, max(last.end, r.end))
        else:
            out.append(r)
    return out


def default_manifest_path(bronze_dir: Path) -> Path:
    return bronze_dir / "_manifests" / "ssi_daily.json"
