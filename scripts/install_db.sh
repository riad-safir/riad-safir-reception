#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DB_NAME="${1:-myriad}"
DB_OWNER="${PGUSER:-$USER}"

echo "rebuilding database ${DB_NAME} owner ${DB_OWNER}"

psql -d postgres -v ON_ERROR_STOP=1 -c \
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${DB_NAME}' AND pid <> pg_backend_pid();" \
  >/dev/null || true

psql -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS ${DB_NAME};"
psql -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE ${DB_NAME} OWNER ${DB_OWNER};"

psql -X -v ON_ERROR_STOP=1 -d "${DB_NAME}" -f "${ROOT}/sql/01_schema.sql"
psql -X -v ON_ERROR_STOP=1 -d "${DB_NAME}" -f "${ROOT}/sql/02_views.sql"
psql -X -v ON_ERROR_STOP=1 -d "${DB_NAME}" -f "${ROOT}/sql/03_seed.sql"
psql -X -v ON_ERROR_STOP=1 -d "${DB_NAME}" -f "${ROOT}/sql/04_rules.sql"

echo "done ${DB_NAME} is ready"
