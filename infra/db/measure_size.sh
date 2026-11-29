#!/usr/bin/env bash
# Local database size, per-table size and what a public dump of N sessions would hold.
# Read-only. Usage: infra/db/measure_size.sh [N ...]   (default windows: 1 3 5, all)
set -euo pipefail
source "$(dirname "$0")/lib.sh"

echo "== database"
src_psql -At -c "SELECT current_database() || ': ' || pg_size_pretty(pg_database_size(current_database()))"

values="$(public_tables | awk '{printf "%s(\x27%s\x27,\x27%s\x27)", (NR>1?",":""), $1, $2}')"

echo "== tables (size includes indexes and TimescaleDB chunks)"
src_psql -P pager=off <<SQL
WITH plan(t, mode) AS (VALUES $values),
tables AS (
  SELECT format('%I.%I', n.nspname, c.relname) AS t, n.nspname, c.oid
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE c.relkind IN ('r', 'p')
    AND n.nspname IN ('ref','mkt','flow','deriv','analytics','exec','risk','ops','public')
),
sized AS (
  SELECT replace(tb.t, '"', '') AS t, tb.nspname,
         CASE WHEN h.hypertable_name IS NULL THEN pg_total_relation_size(tb.oid)
              ELSE hypertable_size(tb.oid::regclass) END AS bytes
  FROM tables tb
  LEFT JOIN timescaledb_information.hypertables h
    ON format('%I.%I', h.hypertable_schema, h.hypertable_name) = tb.t
)
SELECT s.t AS table, pg_size_pretty(s.bytes) AS size,
       CASE WHEN s.nspname = 'ops' THEN 'never (ops)'
            ELSE coalesce(p.mode, 'not dumped') END AS public_dump
FROM sized s LEFT JOIN plan p ON p.t = s.t
ORDER BY s.bytes DESC;
SQL

echo "== upper estimate by window (TimescaleDB sizes scaled by row share; a plain restore is smaller)"
windows=("$@"); [[ ${#windows[@]} -gt 0 ]] || windows=(1 3 5)
total="$(src_psql -At -c "SELECT count(DISTINCT session_date) FROM analytics.bar" </dev/null)"
tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
while read -r t mode <&3; do
  [[ $mode == schema_only ]] && continue
  hyper="$(src_psql -At -c "SELECT count(*) FROM timescaledb_information.hypertables WHERE format('%s.%s', hypertable_schema, hypertable_name) = '$t'" </dev/null)"
  if [[ $hyper == 1 ]]; then size_fn="hypertable_size('$t')"; else size_fn="pg_total_relation_size('$t')"; fi
  bytes="$(src_psql -At -c "SELECT $size_fn" </dev/null)"
  if [[ $mode == by_date ]]; then
    # rows per session, newest first
    src_psql -At -F ' ' -c "SELECT '$t', $bytes, session_date, count(*) FROM $t GROUP BY session_date" </dev/null >>"$tmp"
  else
    echo "$t $bytes full 1" >>"$tmp"
  fi
done 3< <(public_tables)
days="$(src_psql -At -c "SELECT string_agg(d::text, ' ' ORDER BY d DESC) FROM (SELECT DISTINCT session_date d FROM analytics.bar) x" </dev/null)"
for n in "${windows[@]}" "$total"; do
  [[ $n =~ ^[0-9]+$ ]] || die "window must be a number"
  awk -v n="$n" -v days="$days" '
    BEGIN { split(days, d, " "); for (i = 1; i <= n && i in d; i++) keep[d[i]] = 1 }
    $3 == "full" { full += $2; next }
    { size[$1] = $2; all[$1] += $4; if ($3 in keep) inw[$1] += $4 }
    END { s = full; for (t in size) s += size[t] * inw[t] / all[t];
          printf "  last %d session(s): ~%.0f MB\n", n, s / 1048576 }' "$tmp"
done
