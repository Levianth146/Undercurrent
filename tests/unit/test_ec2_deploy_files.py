"""Guards for the EC2 files: loopback only, memory cap, OOM order, tunnel, no address."""

from __future__ import annotations

import ipaddress
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
EC2 = ROOT / "infra" / "ec2"
TUNNEL = EC2 / "cloudflared"
_TUNNEL_ID = "00000000-0000-4000-8000-000000000000"


class _Loader(yaml.SafeLoader):
    pass


def _override() -> dict:
    return yaml.load((EC2 / "docker-compose.public.yml").read_text(), _Loader)["services"]["db"]


def _oom(path: Path) -> int:
    found = re.search(r"^(?:OOMScoreAdjust=|\s+oom_score_adj: )(-?\d+)", path.read_text(), re.M)
    assert found, path.name
    return int(found[1])


def test_database_is_published_on_loopback_only() -> None:
    base = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]["db"]
    assert base["ports"] == ["127.0.0.1:5432:5432"]
    assert "ports" not in _override() and "network_mode" not in _override()


def test_database_is_capped_pinned_and_keeps_its_volume() -> None:
    db = _override()
    assert db["mem_limit"] == "512m"
    assert re.fullmatch(r"timescale/timescaledb:\d+\.\d+\.\d+-pg16", db["image"])
    assert "volumes" not in db  # the named data volume of the base file
    assert db["environment"]["POSTGRES_PASSWORD"].startswith("${POSTGRES_PASSWORD:?")


def test_connections_fit_the_api_pool_and_the_role() -> None:
    from undercurrent.api.public_mode import PUBLIC_DB_POOL

    settings = dict(c.split("=", 1) for c in _override()["command"] if "=" in c)
    role = (ROOT / "infra" / "db" / "readonly_role.sql").read_text()
    limit = int(re.search(r"CONNECTION LIMIT (\d+)", role)[1])  # type: ignore[index]
    reserved_for_superuser = 3
    assert PUBLIC_DB_POOL < limit <= int(settings["max_connections"]) - reserved_for_superuser
    assert int(settings["max_connections"]) <= 20


def test_oom_order_is_api_then_database_then_tunnel_and_never_the_collector() -> None:
    api = _oom(EC2 / "undercurrent-api.service")
    db = _oom(EC2 / "docker-compose.public.yml")
    tunnel = _oom(TUNNEL / "cloudflared.service")
    collector = _oom(EC2 / "undercurrent-collector.service.d-priority.conf")
    assert api > db > tunnel > 0
    # Chosen after every public-site process, but still killable at its own memory cap.
    assert -1000 < collector <= -900


def _render(tmp_path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "sh",
            str(TUNNEL / "render_config.sh"),
            str(TUNNEL / "config.yml.template"),
            str(tmp_path / "config.yml"),
        ],
        env={"PATH": os.environ["PATH"], **env},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.skipif(not shutil.which("envsubst"), reason="needs envsubst (gettext-base)")
def test_tunnel_config_takes_the_hostname_from_the_environment(tmp_path: Path) -> None:
    r = _render(tmp_path, UC_PUBLIC_HOST="api.example.com", UC_TUNNEL_ID=_TUNNEL_ID)
    assert r.returncode == 0, r.stderr
    config = yaml.safe_load((tmp_path / "config.yml").read_text())
    assert config["tunnel"] == _TUNNEL_ID
    assert config["ingress"] == [
        {
            "hostname": "api.example.com",
            "path": "^/v1/",
            "service": "http://127.0.0.1:8000",
        },
        {"service": "http_status:404"},
    ]


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"UC_PUBLIC_HOST": "api.example.com"},
        {"UC_TUNNEL_ID": _TUNNEL_ID},
        {"UC_PUBLIC_HOST": "203.0.113.7", "UC_TUNNEL_ID": _TUNNEL_ID},
        {"UC_PUBLIC_HOST": "a.example.com\n  - service: x", "UC_TUNNEL_ID": _TUNNEL_ID},
        {"UC_PUBLIC_HOST": "api.example.com", "UC_TUNNEL_ID": "../x"},
    ],
)
def test_tunnel_config_refuses_a_missing_or_bad_value(
    tmp_path: Path, env: dict[str, str]
) -> None:
    assert _render(tmp_path, **env).returncode != 0
    assert not (tmp_path / "config.yml").exists()


def _published_files() -> list[Path]:
    files = [ROOT / "docs" / "DEPLOY.md", ROOT / "docs" / "PUBLIC_API_AUDIT.md"]
    for folder in (EC2, ROOT / "infra" / "db"):
        files += [p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    return files


def test_deploy_files_hold_no_public_address() -> None:
    found = []
    for path in _published_files():
        for text in re.findall(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", path.read_text()):
            address = ipaddress.ip_address(text)
            if not (address.is_loopback or address.is_unspecified or address.is_link_local):
                found.append(path.name)
    assert found == []


def test_nothing_deployable_still_uses_the_previous_ingress_or_database() -> None:
    assert not (EC2 / "Caddyfile").exists()
    for path in _published_files():
        if path.suffix != ".md":
            assert not re.search(r"duckdns|supabase|caddy", path.read_text(), re.I), path.name


def test_collector_drop_in_protects_bounds_and_restarts_the_collector() -> None:
    text = (EC2 / "undercurrent-collector.service.d-priority.conf").read_text()
    service = text.split("[Service]", 1)[1]
    settings = [ln for ln in service.splitlines() if ln and not ln.startswith("#")]
    assert settings == [
        "OOMScoreAdjust=-900",
        "MemoryMax=1G",
        "MemorySwapMax=0",
        "Restart=always",
        "RestartSec=5",
    ]
    # Every setting has its reason in the file.
    comments = " ".join(ln.lstrip("# ") for ln in text.splitlines() if ln.startswith("#"))
    for line in settings:
        assert line.split("=")[0] in comments, line
