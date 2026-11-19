"""Wall-clock stage timing + peak RSS for --profile summaries."""

from __future__ import annotations

import resource
import time
from dataclasses import dataclass, field
from typing import Any


def peak_rss_mb() -> float:
    # Linux: ru_maxrss is KB
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


@dataclass
class StageTimer:
    """Accumulate named stage wall times (seconds)."""

    enabled: bool = False
    stages: dict[str, float] = field(default_factory=dict)
    _stack: list[tuple[str, float]] = field(default_factory=list)
    frames: int = 0
    peak_rss_mb: float = 0.0

    def begin(self, name: str) -> None:
        if not self.enabled:
            return
        self._stack.append((name, time.perf_counter()))

    def end(self, name: str | None = None) -> float:
        if not self.enabled or not self._stack:
            return 0.0
        n, t0 = self._stack.pop()
        if name is not None and name != n:
            n = name
        dt = time.perf_counter() - t0
        self.stages[n] = self.stages.get(n, 0.0) + dt
        self.peak_rss_mb = max(self.peak_rss_mb, peak_rss_mb())
        return dt

    def add(self, name: str, seconds: float) -> None:
        if not self.enabled:
            return
        self.stages[name] = self.stages.get(name, 0.0) + seconds
        self.peak_rss_mb = max(self.peak_rss_mb, peak_rss_mb())

    def note_frames(self, n: int) -> None:
        self.frames = int(n)
        self.peak_rss_mb = max(self.peak_rss_mb, peak_rss_mb())

    def summary_line(self, *, prefix: str = "profile") -> str:
        parts = [f"{k}={v:.3f}s" for k, v in self.stages.items()]
        fps = ""
        bronze = self.stages.get("bronze_read", 0.0) + self.stages.get("decode", 0.0)
        if self.frames > 0 and bronze > 0:
            fps = f" frames_per_s={self.frames / bronze:.1f}"
        elif self.frames > 0 and self.stages:
            total = sum(self.stages.values())
            if total > 0:
                fps = f" frames_per_s={self.frames / total:.1f}"
        extra = ""
        try:
            from undercurrent.store.copy_stats import copy_fallback_count

            n_fb = copy_fallback_count()
            extra = f" copy_fallback_n={n_fb}"
        except Exception:  # noqa: BLE001
            extra = ""
        return (
            f"{prefix} frames={self.frames} peak_rss_mb={self.peak_rss_mb:.1f}"
            f"{fps}{extra} " + " ".join(parts)
        ).rstrip()

    def as_dict(self) -> dict[str, Any]:
        return {
            "frames": self.frames,
            "peak_rss_mb": round(self.peak_rss_mb, 2),
            "stages_s": {k: round(v, 4) for k, v in self.stages.items()},
        }
