#!/usr/bin/env bash
# Dump the tables the public read API needs, for a PostgreSQL + TimescaleDB target.
# Data goes through COPY (SELECT ...), which also works for hypertables, whose parent
# table pg_dump would export empty; 05_hypertables.sql recreates them on the target.
# pg_dump never touches ops.*. The only ops data is the limited, allowlisted export of
# ops_export.py.
# Per-day data covers the LOCKED days of docs/locks/hashes_lock.json only: an ingested
# day that is not locked yet is not published.
# Usage: infra/db/dump_public.sh [--sessions N] [--out DIR]   (N: newest N locked days)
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
days="$(locked_days "$DB_DIR/../../docs/locks/hashes_lock.json" "$sessions")"
[[ $days =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}(,[0-9]{4}-[0-9]{2}-[0-9]{2})*$ ]] || die "no locked days"
day_list="'${days//,/\',\'}'"
for day in ${days//,/ }; do
  has="$(src_psql -At -c "SELECT EXISTS (SELECT 1 FROM analytics.bar WHERE session_date = DATE '$day')")"
  [[ $has == t ]] || die "locked day $day has no bars in the source database"
done
echo "locked days: $days"

mkdir -p "$out/data"
t_args=()
while read -r t _; do t_args+=(-t "$t"); done <<<"$tables"

{
  for s in ref mkt flow deriv analytics exec risk ops; do echo "CREATE SCHEMA IF NOT EXISTS $s;"; done
  echo "CREATE EXTENSION IF NOT EXISTS timescaledb;"
  src_pg_dump --schema-only --section=pre-data --no-owner --no-privileges "${t_args[@]}"
} >"$out/00_pre.sql"
in_list="$(awk '{printf "%s\x27%s\x27", (NR>1?",":""), $1}' <<<"$tables")"
hyper_from="FROM timescaledb_information.dimensions d
 WHERE d.dimension_number = 1 AND format('%s.%s', d.hypertable_schema, d.hypertable_name) IN ($in_list)"
src_psql -At -c "SELECT format('SELECT create_hypertable(%L, by_range(%L, INTERVAL %L), create_default_indexes => false);',
  format('%s.%s', d.hypertable_schema, d.hypertable_name), d.column_name, d.time_interval) $hyper_from
 ORDER BY d.hypertable_schema, d.hypertable_name" >"$out/05_hypertables.sql"
# PostgreSQL refuses "ALTER TABLE ONLY ... ADD CONSTRAINT" on a hypertable.
only_args=()
while read -r h; do
  [[ -n $h ]] && only_args+=(-e "s/^ALTER TABLE ONLY ${h//./\\.}\$/ALTER TABLE $h/")
done < <(src_psql -At -c "SELECT format('%s.%s', d.hypertable_schema, d.hypertable_name) $hyper_from")
src_pg_dump --schema-only --section=post-data --no-owner --no-privileges "${t_args[@]}" |
  sed -e '' "${only_args[@]}" >"$out/90_post.sql"
cp "$DB_DIR/ops_stub.sql" "$out/80_ops_stub.sql"

: >"$out/manifest.tsv"
n=0
while read -r t mode <&3; do
  [[ $mode == schema_only ]] && continue
  n=$((n + 1))
  cols="$(src_psql -At -c "SELECT string_agg(quote_ident(attname), ',' ORDER BY attnum) FROM pg_attribute WHERE attrelid = '$t'::regclass AND attnum > 0 AND NOT attisdropped")"
  where=""
  if [[ $mode == by_date ]]; then where="WHERE session_date IN ($day_list)"; fi
  file="$(printf 'data/%02d_%s.copy.gz' "$n" "$t")"
  echo "  $t"
  src_psql -c "COPY (SELECT $cols FROM $t $where) TO STDOUT" </dev/null | gzip -1 >"$out/$file"
  read -r rows bytes < <(zcat "$out/$file" | wc -lc)
  printf '%s\t%s\t%s\t%s\t%s\n' "$file" "$t" "$cols" "$rows" "$bytes" >>"$out/manifest.tsv"
done 3<<<"$tables"

python3 "$DB_DIR/ops_export.py" --out "$out" --days "$days"
cat "$out/ops_manifest.tsv" >>"$out/manifest.tsv" && rm "$out/ops_manifest.tsv"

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
