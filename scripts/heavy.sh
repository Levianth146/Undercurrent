#!/usr/bin/env bash
# Run a heavy command under a hard MemoryMax cap; report peak RSS via /usr/bin/time -v.
# Exit 137 = over budget: fix the code, never raise the cap to make it pass.
# Never runs uncapped: if no cgroup scope can be created, exit 2.
set -euo pipefail
MEM="${HEAVY_MEM:-3G}"

if ! command -v systemd-run >/dev/null 2>&1; then
  echo "heavy.sh: systemd-run not found; cannot enforce MemoryMax=${MEM}" >&2
  exit 2
fi

# MemoryAccounting + hard cap + no swap.
# OOMPolicy=continue: OOM-kill the hog; GNU time then prints RSS. We map
# "terminated by signal 9" → exit 137 because this /usr/bin/time reports status 0.
_PROPS=(
  -p MemoryAccounting=yes
  -p "MemoryMax=${MEM}"
  -p MemorySwapMax=0
  -p OOMPolicy=continue
)

# Payload runs inside the scope: time the command, print stats, force 137 on SIGKILL.
_PAYLOAD=(
  bash -c '
    log=$(mktemp)
    set +e
    /usr/bin/time -v "$@" >"$log" 2>&1
    ec=$?
    cat "$log" >&2
    if grep -q "terminated by signal 9" "$log"; then
      rm -f "$log"
      exit 137
    fi
    if grep -q "terminated by signal" "$log"; then
      sig=$(sed -n "s/.*terminated by signal \\([0-9][0-9]*\\).*/\\1/p" "$log" | head -1)
      rm -f "$log"
      if [ -n "$sig" ]; then exit $((128 + sig)); fi
      exit "$ec"
    fi
    rm -f "$log"
    exit "$ec"
  ' bash
)

# Prefer system scope when root (no --user).
if [[ "$(id -u)" -eq 0 ]]; then
  if systemd-run --scope true >/dev/null 2>&1; then
    exec systemd-run --scope --quiet --expand-environment=no "${_PROPS[@]}" \
      "${_PAYLOAD[@]}" "$@"
  fi
  echo "heavy.sh: systemd-run --scope (system) failed; cannot enforce MemoryMax=${MEM}" >&2
  exit 2
fi

# Non-root: try user scope.
if systemd-run --user --scope true >/dev/null 2>&1; then
  exec systemd-run --user --scope --quiet --expand-environment=no "${_PROPS[@]}" \
    "${_PAYLOAD[@]}" "$@"
fi

echo "heavy.sh: neither system nor --user cgroup scope available; cannot enforce MemoryMax=${MEM}" >&2
exit 2
