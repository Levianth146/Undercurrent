#!/usr/bin/env bash
# Run a heavy command one-at-a-time under a hard memory cap; report peak RSS.
# Exit 137 = over budget: fix the code, never raise the cap to make it pass.
set -euo pipefail
MEM="${HEAVY_MEM:-3G}"
if command -v systemd-run >/dev/null 2>&1 && systemd-run --user --scope true >/dev/null 2>&1; then
  exec systemd-run --user --scope --quiet -p "MemoryMax=${MEM}" -p MemorySwapMax=0 \
    /usr/bin/time -v "$@"
fi
# Fallback when user scopes are unavailable (common on WSL): time only + soft note.
echo "heavy.sh: systemd-run --user unavailable; running under /usr/bin/time -v only (MEM=${MEM})" >&2
exec /usr/bin/time -v "$@"
