#!/usr/bin/env bash
# Load a dump_public.sh directory into an EMPTY database on a PostgreSQL 16 +
# TimescaleDB server.
# Never drops or truncates anything: it stops if the target already has these tables.
# Usage: TARGET_DATABASE_URL=postgresql://... infra/db/restore_public.sh DUMP_DIR
# The client runs in PG_CLIENT_CONTAINER (default: the local db container). The URL is
# read from the environment and never printed.
# Stops first if the data directory has less than 3x the dump's uncompressed data free
# (the data plus twice that for indexes, WAL and sorting).
set -euo pipefail
source "$(dirname "$0")/lib.sh"

dir="${1:?usage: restore_public.sh DUMP_DIR}"
[[ -f $dir/manifest.tsv ]] || die "$dir has no manifest.tsv"
: "${TARGET_DATABASE_URL:?set TARGET_DATABASE_URL}"
export TARGET_DATABASE_URL="${TARGET_DATABASE_URL/postgresql+psycopg:/postgresql:}"
client="${PG_CLIENT_CONTAINER:-$SOURCE_CONTAINER}"

tgt_psql() {
  docker exec -i -e TARGET_DATABASE_URL "$client" \
    sh -c 'exec psql -X -q -v ON_ERROR_STOP=1 -d "$TARGET_DATABASE_URL" "$@"' sh "$@"
}

existing="$(tgt_psql -At -c "SELECT count(*) FROM pg_tables WHERE schemaname IN ('ref','mkt','flow','deriv','analytics','exec','risk','ops')" </dev/null)"
[[ $existing == 0 ]] || die "target already has $existing tables in these schemas; use an empty database"

need_mb="$(awk -F'\t' '{s += $5} END {printf "%d", s * 3 / 1048576 + 1}' "$dir/manifest.tsv")"
free_mb="$(docker exec "$client" df -Pk "${PG_DATA_DIR:-/var/lib/postgresql/data}" | awk 'NR==2 {printf "%d", $4 / 1024}')"
echo "disk: ${free_mb} MB free, ${need_mb} MB required (3x uncompressed data)"
[[ $free_mb -ge $need_mb ]] || die "not enough free disk space for the restore"

echo "schema";  tgt_psql -1 <"$dir/00_pre.sql" >/dev/null
echo "hypertables"; tgt_psql -1 <"$dir/05_hypertables.sql" >/dev/null
echo "ops tables";  tgt_psql -1 <"$dir/80_ops_stub.sql" >/dev/null
while IFS=$'\t' read -r file table cols rows _ <&3; do
  echo "data    $table ($rows rows)"
  zcat "$dir/$file" | tgt_psql -c "SET statement_timeout = 0" -c "COPY $table ($cols) FROM STDIN"
done 3<"$dir/manifest.tsv"
echo "indexes";     { echo "SET statement_timeout = 0;"; cat "$dir/90_post.sql"; } | tgt_psql >/dev/null
echo "sequences";   tgt_psql <"$dir/95_sequences.sql" >/dev/null
# Index-only scans (ix_quote_day_cover) need the visibility map.
echo "vacuum";      tgt_psql -c "SET statement_timeout = 0" -c "VACUUM ANALYZE" </dev/null

bad=0
while IFS=$'\t' read -r file table cols rows _ <&3; do
  got="$(tgt_psql -At -c "SELECT count(*) FROM $table" </dev/null)"
  if [[ $got != "$rows" ]]; then echo "ROW COUNT MISMATCH $table: dump $rows, target $got"; bad=1; fi
done 3<"$dir/manifest.tsv"
# Everything outside the allowlist must be empty in the public database.
leaked="$(tgt_psql -At -c "SELECT
    (SELECT count(*) FROM ops.conn_event)
  + (SELECT count(*) FROM ops.stage_run
     WHERE started_at IS NOT NULL OR input_fingerprint NOT IN ('', 'DIRTY:'))
  + (SELECT count(*) FROM ops.dq_issue
     WHERE detected_at IS NOT NULL OR data_ts IS NOT NULL OR provider IS NOT NULL
        OR run_id IS NOT NULL)
  + (SELECT count(*) FROM ops.audit_log
     WHERE ts IS NOT NULL OR before_state IS NOT NULL OR action <> 'ENGINE_RUN')" </dev/null)"
echo "ops rows outside the allowlist: $leaked"
[[ $leaked == 0 ]] || bad=1
tgt_psql -At -c "SELECT 'target size: ' || pg_size_pretty(pg_database_size(current_database()))" </dev/null
[[ $bad == 0 ]] || die "restore checks failed"
echo "restore verified"
