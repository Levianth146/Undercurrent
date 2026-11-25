"""Send ONE scrubbed test exception to Sentry for owner UI verification.

Usage (with a real DSN in the env for the target)::

    uv run python -m undercurrent.common.sentry_selftest --target api
    uv run python -m undercurrent.common.sentry_selftest --target cycle
    uv run python -m undercurrent.common.sentry_selftest --target collector

The event message deliberately embeds fake secrets; before_send must redact them
before the event reaches Sentry. Never use real credentials here.
"""

from __future__ import annotations

import argparse
import sys

from undercurrent.common.sentry_setup import (
    capture_ops_failure,
    init_api_sentry,
    init_sentry,
    register_secret,
    sentry_enabled,
)
from undercurrent.common.settings import get_settings

_FAKE_TOKEN = "FAKESECRET_e1f2g3h4i5j6k7l8m9n0"
_FAKE_ACCESS = "FAKE_ACCESS_TOKEN_VALUE_xyz"
_FAKE_ACCOUNT = "FAKEACCOUNT999"


def _build_payload() -> str:
    return (
        f"sentry_selftest token={_FAKE_TOKEN} "
        f'"access_token": "{_FAKE_ACCESS}" '
        f"wss://neo.example/stream?token={_FAKE_TOKEN}&account={_FAKE_ACCOUNT}"
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--target",
        choices=("api", "cycle", "collector"),
        required=True,
        help="Which DSN / server_name profile to use",
    )
    args = p.parse_args(argv)
    settings = get_settings()

    if args.target == "api":
        ok = init_api_sentry(
            settings.sentry_dsn_api,
            environment=settings.sentry_environment,
            settings=settings,
        )
    elif args.target == "cycle":
        ok = init_sentry(
            dsn=settings.sentry_dsn_cycle,
            server_name="cycle-dev" if settings.sentry_environment == "dev" else "cycle-ec2",
            environment=settings.sentry_environment,
            settings=settings,
        )
    else:
        ok = init_sentry(
            dsn=settings.sentry_dsn_collector,
            server_name="collector-ec2",
            environment=settings.sentry_environment,
            settings=settings,
        )

    if not ok or not sentry_enabled():
        print(
            "Sentry disabled (empty DSN, CI, or SENTRY_DISABLED). Set the target DSN and re-run.",
            file=sys.stderr,
        )
        return 2

    register_secret(_FAKE_TOKEN)
    register_secret(_FAKE_ACCESS)
    register_secret(_FAKE_ACCOUNT)

    try:
        raise RuntimeError(_build_payload())
    except RuntimeError as exc:
        capture_ops_failure(
            "sentry_selftest",
            exc=exc,
            fingerprint=["selftest", args.target],
            target=args.target,
        )

    import sentry_sdk

    sentry_sdk.flush(timeout=5.0)
    print(f"sentry_selftest: sent one event for target={args.target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
