"""Start API + built web (StaticFiles) for e2e; never skip on missing WEB_BASE_URL."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web"
DIST = WEB / "dist"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


@pytest.fixture(scope="session")
def web_base_url() -> Iterator[str]:
    """Build SPA if needed and boot uvicorn with current code on a free port.

    WEB_BASE_URL may override the URL *after* we start (or point at an
    already-running server). Default base remains http://127.0.0.1:8000 when
    that port is free; otherwise we pick an ephemeral port so we never reuse a
    stale process.
    """
    host = "127.0.0.1"
    preferred = 8000
    port = preferred if not _port_open(host, preferred) else _free_port()

    override = os.environ.get("WEB_BASE_URL")
    if override and _port_open(host, preferred) and "8000" in override:
        # Explicit reuse only when caller already has a live server on 8000
        yield override.rstrip("/")
        return

    index = DIST / "index.html"
    src_root = WEB / "src"
    need_build = not index.exists()
    if not need_build and src_root.exists():
        mtimes = (p.stat().st_mtime for p in src_root.rglob("*") if p.is_file())
        newest_src = max(mtimes, default=0.0)
        need_build = newest_src > index.stat().st_mtime
    if need_build:
        build = subprocess.run(
            ["npm", "run", "build"],
            cwd=WEB,
            capture_output=True,
            text=True,
            check=False,
        )
        if build.returncode != 0:
            pytest.fail(f"web build failed:\n{build.stdout}\n{build.stderr}")

    env = os.environ.copy()
    env["UC_WEB_DIST"] = str(DIST)
    # Loopback e2e SPA has no VITE_UC_API_KEY; clear server key so reads stay open.
    env.pop("UC_API_KEY", None)
    # DEVNULL: capturing stdout without a reader fills the OS pipe under heavy
    # e2e load (4 viewports) and deadlocks uvicorn mid-suite.
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "undercurrent.api.main:app",
            "--host",
            host,
            "--port",
            str(port),
        ],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    deadline = time.time() + 60
    while time.time() < deadline:
        if proc.poll() is not None:
            pytest.fail(f"uvicorn exited early (code={proc.returncode})")
        if _port_open(host, port):
            break
        time.sleep(0.25)
    else:
        proc.kill()
        pytest.fail("uvicorn did not become ready")

    url = f"http://{host}:{port}"
    os.environ["WEB_BASE_URL"] = url
    try:
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope="session")
def screenshot_dir() -> Path:
    out = Path(os.environ.get("WEB_SCREENSHOT_DIR", str(ROOT / "report" / "figures" / "web")))
    out.mkdir(parents=True, exist_ok=True)
    return out
