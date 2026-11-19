"""bronze_file_hashes streams + caches digests by (relpath, size, mtime_ns)."""

from __future__ import annotations

from pathlib import Path

import pytest

from undercurrent.ops import fingerprints as fp


def test_bronze_file_hashes_streams_and_caches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fp, "FINGERPRINT_CACHE_ROOT", tmp_path / "fp")
    day = tmp_path / "bronze" / "2026-11-16" / "NEO"
    day.mkdir(parents=True)
    f = day / "type1-09.jsonl"
    f.write_bytes(b"hello-bronze-" + b"x" * 100)
    root = tmp_path / "bronze"

    h1 = fp.bronze_file_hashes(root, "2026-11-16", provider="NEO")
    assert "2026-11-16/NEO/type1-09.jsonl" in h1
    digest = h1["2026-11-16/NEO/type1-09.jsonl"]
    cache_p = tmp_path / "fp" / "2026-11-16.json"
    assert cache_p.is_file()

    h2 = fp.bronze_file_hashes(root, "2026-11-16", provider="NEO")
    assert h2 == h1

    f.write_bytes(b"changed")
    h3 = fp.bronze_file_hashes(root, "2026-11-16", provider="NEO")
    assert h3["2026-11-16/NEO/type1-09.jsonl"] != digest


def test_sha256_file_never_uses_read_bytes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    p = tmp_path / "blob.bin"
    p.write_bytes(b"a" * (9 * 1024 * 1024))

    def boom(self: Path) -> bytes:  # noqa: ARG001
        raise AssertionError("read_bytes must not be used")

    monkeypatch.setattr(Path, "read_bytes", boom)
    digest = fp._sha256_file_streamed(p)
    assert len(digest) == 64
