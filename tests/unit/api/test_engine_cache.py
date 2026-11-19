"""One process-wide Engine via lru_cache."""

from __future__ import annotations

from undercurrent.api import deps as deps_mod


def test_get_engine_cached(monkeypatch) -> None:
    calls = {"n": 0}

    class FakeEng:
        pass

    def fake_make() -> FakeEng:
        calls["n"] += 1
        return FakeEng()

    deps_mod.get_engine.cache_clear()
    monkeypatch.setattr(deps_mod, "make_engine", fake_make)
    a = deps_mod.get_engine()
    b = deps_mod.get_engine()
    assert a is b
    assert calls["n"] == 1
    deps_mod.get_engine.cache_clear()
