#!/bin/sh
# backend/entrypoint.sh (TUKE KPI Student PaaS / Coolify)
# Auto-bootstraps the SQLite WAL database with schema + seeder on a named volume,
# enforces strict 0700/0600 permissions, and launches Gunicorn.
set -eu

# If a custom command is passed (e.g. pytest, python -c ...), execute it directly
if [ "$#" -gt 0 ]; then
  exec "$@"
fi

DB_PATH="${DATABASE_PATH:-/app/data/mais.sqlite}"
DATA_DIR="$(dirname "$DB_PATH")"
SYLLABI_PATH="${SYLLABI_DIR:-$DATA_DIR/syllabi}"
BACKUP_DIR="$DATA_DIR/backups"

# Prefer image-baked SQL files so fresh named volumes bootstrap cleanly without host bind mounts
if [ -n "${SCHEMA_PATH:-}" ]; then
  RESOLVED_SCHEMA="$SCHEMA_PATH"
elif [ -f "/app/init_sql/01_schema.sql" ]; then
  RESOLVED_SCHEMA="/app/init_sql/01_schema.sql"
else
  RESOLVED_SCHEMA="$DATA_DIR/01_schema.sql"
fi

if [ -n "${SEED_PATH:-}" ]; then
  RESOLVED_SEED="$SEED_PATH"
elif [ -f "/app/init_sql/02_seed.sql" ]; then
  RESOLVED_SEED="/app/init_sql/02_seed.sql"
else
  RESOLVED_SEED="$DATA_DIR/02_seed.sql"
fi

# Ensure data, syllabi, and backups directories exist with owner-only permissions
mkdir -p "$DATA_DIR" "$SYLLABI_PATH" "$BACKUP_DIR"
chmod 700 "$DATA_DIR" "$SYLLABI_PATH" "$BACKUP_DIR" 2>/dev/null || true

# ── 1. Apply DDL Schema (if DB not created or tables missing) ─────────────────
if [ ! -f "$DB_PATH" ]; then
  echo "[entrypoint] Database not found – creating SQLite WAL database at $DB_PATH"
  sqlite3 "$DB_PATH" "PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;"

  if [ -f "$RESOLVED_SCHEMA" ] && [ -s "$RESOLVED_SCHEMA" ]; then
    echo "[entrypoint] Applying DDL schema from $RESOLVED_SCHEMA"
    sqlite3 "$DB_PATH" ".read $RESOLVED_SCHEMA"
  else
    echo "[entrypoint] WARNING: Schema file not found at $RESOLVED_SCHEMA"
  fi

  if [ -f "$RESOLVED_SEED" ] && [ -s "$RESOLVED_SEED" ]; then
    echo "[entrypoint] Applying base reference SQL seed from $RESOLVED_SEED"
    sqlite3 "$DB_PATH" "PRAGMA foreign_keys=ON;" ".read $RESOLVED_SEED"
  fi

  echo "[entrypoint] SQLite WAL database and base schema initialized."
else
  echo "[entrypoint] Database exists at $DB_PATH."
  if [ -f "$RESOLVED_SCHEMA" ] && [ -s "$RESOLVED_SCHEMA" ]; then
    echo "[entrypoint] Ensuring all schema tables exist..."
    sqlite3 "$DB_PATH" ".read $RESOLVED_SCHEMA"
  fi
fi

# ── 2. Run Self-Healing Schema Redundancy Migration ───────────────────────────
echo "[entrypoint] Verifying database schema redundancy and column integrity..."
python -c "from app import create_app; from core.migrations import ensure_schema_redundancy; app = create_app(); ensure_schema_redundancy(app)" || {
  echo "[entrypoint] WARNING: Schema redundancy check returned non-zero."
}

# ── 3. Run Idempotent Python Seeder (Bcrypt hashes + Fernet encryption) ────────
echo "[entrypoint] Executing idempotent institutional Python seeder..."
python -m core.seeder || {
  echo "[entrypoint] WARNING: Seeder encountered a non-fatal warning or already seeded."
}

# Restrict SQLite DB, WAL/SHM artifacts, and backup files to owner-only (0600)
chmod 600 "$DB_PATH" "${DB_PATH}"* "$BACKUP_DIR"/* 2>/dev/null || true

# ── 4. Launch Gunicorn WSGI Server ─────────────────────────────────────────────
echo "[entrypoint] Starting Gunicorn (workers=${GUNICORN_WORKERS:-2})..."
exec gunicorn \
  --workers "${GUNICORN_WORKERS:-2}" \
  --threads 2 \
  --bind 0.0.0.0:5000 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile - \
  "app:create_app()"
