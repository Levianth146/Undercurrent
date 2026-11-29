"""Start API + built web (StaticFiles) for e2e; never skip on missing WEB_BASE_URL."""

from __future__ import annotations

import contextlib
import os
import re
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web"
# Own output dir: web/dist may have been built with a real browser DSN (.env.local).
DIST = WEB / "node_modules" / ".cache" / "uc-e2e-dist"
_EMBEDDED_DSN = re.compile(r"https://[0-9a-f]{16,}@[A-Za-z0-9.-]*sentry")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


@contextlib.contextmanager
def _serve(port: int, extra_env: dict[str, str]) -> Iterator[str]:
    """Boot uvicorn on loopback ``port`` serving the e2e build; terminate on exit."""
    host = "127.0.0.1"
    env = {**os.environ, **extra_env}
    env["UC_WEB_DIST"] = str(DIST)
    # Loopback e2e SPA has no VITE_UC_API_KEY; force empty so pydantic .env
    # cannot re-enable require_api_key (env var wins over env_file).
    env["UC_API_KEY"] = ""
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
    try:
        deadline = time.time() + 60
        while time.time() < deadline:
            if proc.poll() is not None:
                pytest.fail(f"uvicorn exited early (code={proc.returncode})")
            if _port_open(host, port):
                break
            time.sleep(0.25)
        else:
            pytest.fail("uvicorn did not become ready")
        yield f"http://{host}:{port}"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope="session")
def web_base_url() -> Iterator[str]:
    """Build SPA if needed and boot a **fresh** uvicorn on an ephemeral port.

    Never reuse a running ``make api`` / ``make api-dev`` / other server
    (stale code). ``WEB_BASE_URL`` is set by this fixture after boot for
    child tooling; it is not an input that points at an external process.
    """
    # Always ephemeral so we never collide with or attach to a developer API.
    port = _free_port()

    index = DIST / "index.html"
    src_root = WEB / "src"
    need_build = not index.exists()
    if not need_build and src_root.exists():
        mtimes = (p.stat().st_mtime for p in src_root.rglob("*") if p.is_file())
        newest_src = max(mtimes, default=0.0)
        need_build = newest_src > index.stat().st_mtime
    if need_build:
        build = subprocess.run(
            ["npm", "run", "build", "--", "--outDir", str(DIST), "--emptyOutDir"],
            cwd=WEB,
            # Process env wins over .env* files: no browser Sentry during e2e.
            env={**os.environ, "VITE_SENTRY_DSN_WEB": "", "VITE_CI": "1"},
            capture_output=True,
            text=True,
            check=False,
        )
        if build.returncode != 0:
            pytest.fail(f"web build failed:\n{build.stdout}\n{build.stderr}")

    if any(_EMBEDDED_DSN.search(p.read_text(errors="ignore")) for p in DIST.rglob("*.js")):
        pytest.fail("e2e web bundle embeds a Sentry DSN")  # never print the match

    with _serve(port, {}) as url:
        os.environ["WEB_BASE_URL"] = url
        yield url


@pytest.fixture(scope="session")
def public_web_base_url(web_base_url: str) -> Iterator[str]:
    """A second fresh API on the same build, with PUBLIC_READONLY on.

    Provider credentials are blanked because the public API refuses to start with them.
    """
    del web_base_url  # builds the SPA first
    blank = dict.fromkeys(
        (
            "NEO_USERNAME",
            "NEO_PASSWORD",
            "SSI_CLIENT_ID",
            "SSI_API_KEY",
            "SSI_API_SECRET",
            "SSI_PRIVATE_KEY",
            "SENTRY_DSN_API",
        ),
        "",
    )
    # Every browser here shares one IP; the limits themselves are covered by unit tests.
    public = {"PUBLIC_READONLY": "true", "UC_RATE_COMPUTE_PER_MIN": "600"}
    with _serve(_free_port(), {**blank, **public}) as url:
        yield url


@pytest.fixture(scope="session")
def screenshot_dir() -> Path:
    # Run output goes to a git-ignored dir; curated report figures are copied into
    # report/figures/web/ deliberately (never overwritten by an e2e run).
    out = Path(os.environ.get("WEB_SCREENSHOT_DIR", str(ROOT / "reports" / "e2e-screens")))
    out.mkdir(parents=True, exist_ok=True)
    return out
