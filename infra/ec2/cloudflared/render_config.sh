#!/bin/sh
# Usage: render_config.sh TEMPLATE OUT   (UC_PUBLIC_HOST, UC_TUNNEL_ID in the environment)
# Refuses a missing or malformed value, so a bad env file never becomes a tunnel config.
set -eu

fail() { echo "error: $*" >&2; exit 1; }

# The whole value must match: a newline would otherwise add lines to the config.
valid() { [ "$(printf '%s' "$1" | wc -l)" -eq 0 ] && printf '%s' "$1" | grep -Eqx "$2"; }

valid "${UC_PUBLIC_HOST:-}" '([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}' ||
  fail "UC_PUBLIC_HOST must be a lower-case DNS name"
valid "${UC_TUNNEL_ID:-}" '[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}' ||
  fail "UC_TUNNEL_ID must be the tunnel UUID"

export UC_PUBLIC_HOST UC_TUNNEL_ID
envsubst '${UC_PUBLIC_HOST} ${UC_TUNNEL_ID}' <"$1" >"$2"
