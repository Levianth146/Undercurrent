#!/usr/bin/env bash
# After a restore: request every public GET endpoint for every locked day, through the
# public hostname, and report count, p50/p95/max time and every non-200.
# Usage: UC_PUBLIC_HOST=<api hostname> [UC_WEB_ORIGIN=https://<web origin>]
#        [UC_LOCK_FILE=.../docs/locks/hashes_lock.json] infra/db/prewarm.sh
#        [--symbols VIC,SSI] [--slots 10:30]
# Exits non-zero on any non-200. Read-only; needs python3, no docker and no database URL.
set -euo pipefail
exec python3 -I "$(dirname "$0")/prewarm.py" "$@"
