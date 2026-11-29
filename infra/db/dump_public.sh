#!/usr/bin/env bash
# Dump the tables the public read API needs, as plain PostgreSQL (no TimescaleDB).
# Data goes through COPY (SELECT ...), which also works for hypertables, whose parent
# table pg_dump would export empty. ops.* is never dumped.
# Usage: infra/db/dump_public.sh [--sessions N] [--out DIR]
# Run while no ingest or cycle is writing.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

sessions=""
out="var/public_dump/$(date -u +%Y%m%dT%H%M%SZ)"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --sessions) sessions="${2:?}"; shift 2 ;;
    --out) out="${2:?}"; shift 2 ;;
    *) die "unknown argument: $1" ;;
  esac
done
[[ -z $sessions || $sessions =~ ^[1-9][0-9]*$ ]] || die "--sessions needs a positive number"
[[ ! -e $out || -z "$(ls -A "$out" 2>/dev/null)" ]] || die "$out is not empty"

tables="$(public_tables)"
min_date=""
if [[ -n $sessions ]]; then
  min_date="$(src_psql -At -c "SELECT min(d) FROM (SELECT DISTINCT session_date AS d FROM analytics.bar ORDER BY d DESC LIMIT $sessions) x")"
  [[ $min_date =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || die "no sessions in analytics.bar"
  echo "session window: from $min_date"
fi

mkdir -p "$out/data"
t_args=()
while read -r t _; do t_args+=(-t "$t"); done <<<"$tables"

{
  for s in ref mkt flow deriv analytics exec risk ops; do echo "CREATE SCHEMA IF NOT EXISTS $s;"; done
  src_pg_dump --schema-only --section=pre-data --no-owner --no-privileges "${t_args[@]}"
} >"$out/00_pre.sql"
src_pg_dump --schema-only --section=post-data --no-owner --no-privileges "${t_args[@]}" >"$out/90_post.sql"
cp "$DB_DIR/ops_stub.sql" "$out/80_ops_stub.sql"

: >"$out/manifest.tsv"
n=0
while read -r t mode <&3; do
  [[ $mode == schema_only ]] && continue
  n=$((n + 1))
  cols="$(src_psql -At -c "SELECT string_agg(quote_ident(attname), ',' ORDER BY attnum) FROM pg_attribute WHERE attrelid = '$t'::regclass AND attnum > 0 AND NOT attisdropped")"
  where=""
  if [[ $mode == by_date && -n $min_date ]]; then where="WHERE session_date >= DATE '$min_date'"; fi
  file="$(printf 'data/%02d_%s.copy.gz' "$n" "$t")"
  echo "  $t"
  src_psql -c "COPY (SELECT $cols FROM $t $where) TO STDOUT" </dev/null | gzip -1 >"$out/$file"
  rows="$(zcat "$out/$file" | wc -l)"
  printf '%s\t%s\t%s\t%s\n' "$file" "$t" "$cols" "$rows" >>"$out/manifest.tsv"
done 3<<<"$tables"

in_list="$(awk '{printf "%s\x27%s\x27", (NR>1?",":""), $1}' <<<"$tables")"
src_psql -At >"$out/95_sequences.sql" <<SQL
SELECT format('SELECT pg_catalog.setval(%L, %s, true);', s.schemaname || '.' || s.sequencename, s.last_value)
FROM pg_sequences s
JOIN pg_class c ON c.oid = format('%I.%I', s.schemaname, s.sequencename)::regclass
JOIN pg_depend d ON d.objid = c.oid AND d.deptype = 'a'
JOIN pg_class o ON o.oid = d.refobjid
JOIN pg_namespace n ON n.oid = o.relnamespace
WHERE s.last_value IS NOT NULL AND n.nspname || '.' || o.relname IN ($in_list);
SQL

echo "dump written to $out ($(du -sh "$out" | cut -f1) compressed)"
