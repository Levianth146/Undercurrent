#!/usr/bin/env bash
# Load a dump_public.sh directory into an EMPTY PostgreSQL 15+ database.
# Never drops or truncates anything: it stops if the target already has these tables.
# Usage: TARGET_DATABASE_URL=postgresql://... infra/db/restore_public.sh DUMP_DIR
# The client runs in PG_CLIENT_CONTAINER (default: the local db container). The URL is
# read from the environment and never printed.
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

echo "schema";  tgt_psql -1 <"$dir/00_pre.sql" >/dev/null
while IFS=$'\t' read -r file table cols rows <&3; do
  echo "data    $table ($rows rows)"
  zcat "$dir/$file" | tgt_psql -c "SET statement_timeout = 0" -c "COPY $table ($cols) FROM STDIN"
done 3<"$dir/manifest.tsv"
echo "ops (empty)"; tgt_psql -1 <"$dir/80_ops_stub.sql" >/dev/null
echo "indexes";     { echo "SET statement_timeout = 0;"; cat "$dir/90_post.sql"; } | tgt_psql >/dev/null
echo "sequences";   tgt_psql <"$dir/95_sequences.sql" >/dev/null
# Index-only scans (ix_quote_day_cover) need the visibility map.
echo "vacuum";      tgt_psql -c "SET statement_timeout = 0" -c "VACUUM ANALYZE" </dev/null

bad=0
while IFS=$'\t' read -r file table cols rows <&3; do
  got="$(tgt_psql -At -c "SELECT count(*) FROM $table" </dev/null)"
  if [[ $got != "$rows" ]]; then echo "ROW COUNT MISMATCH $table: dump $rows, target $got"; bad=1; fi
done 3<"$dir/manifest.tsv"
ops_rows="$(tgt_psql -At -c "SELECT (SELECT count(*) FROM ops.audit_log) + (SELECT count(*) FROM ops.dq_issue) + (SELECT count(*) FROM ops.stage_run) + (SELECT count(*) FROM ops.conn_event)" </dev/null)"
echo "ops rows in target: $ops_rows"
tgt_psql -At -c "SELECT 'target size: ' || pg_size_pretty(pg_database_size(current_database()))" </dev/null
[[ $bad == 0 ]] || die "row counts differ"
echo "restore verified"
