# Shared by the public-database scripts. Source clients run inside the local db
# container, so the host needs only docker and no password is read or printed.
SOURCE_CONTAINER="${SOURCE_CONTAINER:-undercurrent-db-1}"
SOURCE_USER="${SOURCE_USER:-undercurrent}"
SOURCE_DB="${SOURCE_DB:-undercurrent}"
DB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

die() { echo "error: $*" >&2; exit 1; }

src_psql() {
  docker exec -i "$SOURCE_CONTAINER" psql -X -v ON_ERROR_STOP=1 \
    -U "$SOURCE_USER" -d "$SOURCE_DB" "$@"
}

src_pg_dump() {
  docker exec -i "$SOURCE_CONTAINER" pg_dump -U "$SOURCE_USER" -d "$SOURCE_DB" "$@"
}

# "table mode" lines; refuses any ops table.
public_tables() {
  local list
  list="$(grep -vE '^\s*(#|$)' "$DB_DIR/public_tables.txt" | awk '{print $1, $2}')"
  if grep -qE '^"?ops"?\.' <<<"$list"; then die "public_tables.txt lists an ops table"; fi
  if grep -vqE '^[a-z_]+\.[a-z_]+ (full|by_date|schema_only)$' <<<"$list"; then
    die "bad line in public_tables.txt"
  fi
  printf '%s\n' "$list"
}
