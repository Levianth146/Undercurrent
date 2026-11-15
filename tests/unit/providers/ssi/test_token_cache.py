from __future__ import annotations

import os
import stat
from pathlib import Path

from undercurrent.providers.ssi.auth import AuthError, FileTokenCache, map_sdk_auth_error


def test_token_cache_chmod_600(tmp_path: Path) -> None:
    path = tmp_path / "ssi_token.json"
    cache = FileTokenCache(path)
    cache.save({"access_token": "secret-token-value"})
    mode = stat.S_IMODE(path.stat().st_mode)
    assert mode == 0o600
    assert "secret-token-value" not in repr(cache)


def test_map_sdk_auth_error() -> None:
    class AuthenticationError(Exception):
        pass

    assert isinstance(map_sdk_auth_error(AuthenticationError("x")), AuthError)
    assert isinstance(map_sdk_auth_error(RuntimeError("[401] unauthorized")), AuthError)
    assert isinstance(map_sdk_auth_error(RuntimeError("token expired")), AuthError)
    assert map_sdk_auth_error(RuntimeError("timeout")) is None


def test_token_file_not_world_readable(tmp_path: Path) -> None:
    path = tmp_path / "t.json"
    FileTokenCache(path).save({"access_token": "x"})
    assert not (path.stat().st_mode & stat.S_IROTH)
    assert os.access(path, os.R_OK)
