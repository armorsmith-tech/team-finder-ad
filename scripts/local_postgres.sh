#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")/.." && pwd)"
pg_bin="${PG_BIN:-/usr/lib/postgresql/18/bin}"
pg_root="$project_dir/.local-postgres"
port="${POSTGRES_PORT:-55439}"
install -d -m 700 "$pg_root" "$pg_root/socket"
case "${1:-start}" in
  start)
    if [[ ! -f "$pg_root/data/PG_VERSION" ]]; then
      "$pg_bin/initdb" -D "$pg_root/data" --auth-local=peer --auth-host=scram-sha-256 > "$pg_root/init.log"
    fi
    if ! "$pg_bin/pg_ctl" -D "$pg_root/data" status > /dev/null 2>&1; then
      "$pg_bin/pg_ctl" -D "$pg_root/data" -l "$pg_root/server.log" -o "-k '$pg_root/socket' -p $port -c listen_addresses=''" start
    fi
    if ! "$pg_bin/psql" -h "$pg_root/socket" -p "$port" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='team_finder'" | rg -q '^1$'; then
      "$pg_bin/createdb" -h "$pg_root/socket" -p "$port" team_finder
    fi
    printf 'Private PostgreSQL socket: %s, port: %s\n' "$pg_root/socket" "$port"
    ;;
  stop) "$pg_bin/pg_ctl" -D "$pg_root/data" -m fast stop ;;
  status) "$pg_bin/pg_ctl" -D "$pg_root/data" status ;;
  *) printf 'Usage: bash scripts/local_postgres.sh [start|stop|status]\n' >&2; exit 2 ;;
esac
