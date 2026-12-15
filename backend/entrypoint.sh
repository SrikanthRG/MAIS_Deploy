#!/bin/sh
# backend/entrypoint.sh
# Auto-bootstraps the SQLite WAL database with schema + seeder, then launches Gunicorn.
set -eu

# If a custom command is passed (e.g. pytest, python -c ...), execute it directly
if [ "$#" -gt 0 ]; then
  exec "$@"
fi

DB_PATH="${DATABASE_PATH:-/app/data/mais.sqlite}"
SCHEMA_PATH="${SCHEMA_PATH:-/app/data/01_schema.sql}"
SEED_PATH="${SEED_PATH:-/app/data/02_seed.sql}"

# Ensure data, syllabi, and backups directories exist with restricted permissions
mkdir -p "$(dirname "$DB_PATH")" "${SYLLABI_DIR:-/app/data/syllabi}" /app/data/backups
chmod 700 "$(dirname "$DB_PATH")" "${SYLLABI_DIR:-/app/data/syllabi}" /app/data/backups 2>/dev/null || true

# ── 1. Apply DDL Schema (if DB not created or tables missing) ─────────────────
if [ ! -f "$DB_PATH" ]; then
  echo "[entrypoint] Database not found – creating SQLite WAL database at $DB_PATH"
  sqlite3 "$DB_PATH" "PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;"

  if [ -f "$SCHEMA_PATH" ] && [ -s "$SCHEMA_PATH" ]; then
    echo "[entrypoint] Applying DDL schema from $SCHEMA_PATH"
    sqlite3 "$DB_PATH" ".read $SCHEMA_PATH"
  else
    echo "[entrypoint] WARNING: Schema file not found at $SCHEMA_PATH"
  fi

  if [ -f "$SEED_PATH" ] && [ -s "$SEED_PATH" ]; then
    echo "[entrypoint] Applying base reference SQL seed from $SEED_PATH"
    sqlite3 "$DB_PATH" "PRAGMA foreign_keys=ON;" ".read $SEED_PATH"
  fi

  echo "[entrypoint] SQLite WAL database and base schema initialized."
else
  echo "[entrypoint] Database exists at $DB_PATH."
  if [ -f "$SCHEMA_PATH" ] && [ -s "$SCHEMA_PATH" ]; then
    echo "[entrypoint] Ensuring all schema tables exist..."
    sqlite3 "$DB_PATH" ".read $SCHEMA_PATH"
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

# Restrict SQLite DB and WAL artifact file permissions to owner-only
chmod 600 "$DB_PATH" "${DB_PATH}"* 2>/dev/null || true

# ── 4. Launch Gunicorn WSGI Server ─────────────────────────────────────────────
echo "[entrypoint] Starting Gunicorn (workers=${GUNICORN_WORKERS:-4})..."
exec gunicorn \
  --workers "${GUNICORN_WORKERS:-4}" \
  --threads 2 \
  --bind 0.0.0.0:5000 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile - \
  "app:create_app()"
