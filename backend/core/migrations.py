"""
backend/core/migrations.py
Database Redundancy, Self-Healing Schema Migration & Legacy PII Encryption Engine.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Ensures persistent SQLite databases never crash due to schema drift or missing columns,
encrypts any legacy plaintext UserProfile PII columns in place, and creates chmod 600 backups.
"""
import os
import shutil
import logging
from sqlalchemy import text, inspect
from core.database import db
from core.crypto import crypto_manager

logger = logging.getLogger("core.migrations")

REQUIRED_SCHEMA_COLUMNS = {
    "student_profiles": {
        "study_group": "TEXT DEFAULT '1-INF-A'",
        "academic_status": "TEXT DEFAULT 'ACTIVE'",
        "dob_enc": "TEXT",
        "address_enc": "TEXT",
    },
    "courses": {
        "abbreviation": "TEXT",
        "academic_year": "TEXT DEFAULT '2026/2027'",
        "term": "TEXT DEFAULT 'WT'",
        "language": "TEXT DEFAULT 'SK'",
        "is_open_elective": "INTEGER DEFAULT 0",
        "is_compulsory": "INTEGER DEFAULT 0",
        "default_room_id": "INTEGER REFERENCES rooms(id)",
        "default_room_number": "TEXT",
    },
    "course_allocations": {
        "room_id": "INTEGER REFERENCES rooms(id)",
        "room": "TEXT",
    },
    "rooms": {
        "room_number": "TEXT",
        "abbreviation": "TEXT",
        "name": "TEXT",
        "capacity": "INTEGER DEFAULT 30",
        "building": "TEXT DEFAULT 'L9'",
        "room_type": "TEXT DEFAULT 'LECTURE_HALL'",
        "facilities_json": "TEXT DEFAULT '[]'",
        "equipment_json": "TEXT DEFAULT '[]'",
        "seating_capacity": "INTEGER DEFAULT 30",
        "is_active": "INTEGER DEFAULT 1",
    },
    "timetable_slots": {
        "room": "TEXT",
        "room_id": "INTEGER REFERENCES rooms(id)",
        "session_date": "DATE",
    },
    "exam_schedules": {
        "room": "TEXT",
        "room_id": "INTEGER REFERENCES rooms(id)",
    },
    "learning_materials": {
        "material_type": "TEXT DEFAULT 'DOCUMENT'",
        "is_hidden": "INTEGER DEFAULT 0",
        "week_number": "INTEGER DEFAULT 1",
        "topic": "TEXT",
        "version": "INTEGER DEFAULT 1",
        "release_at": "DATETIME",
    },
    "users": {
        "mfa_enabled": "INTEGER DEFAULT 0",
        "failed_login_attempts": "INTEGER DEFAULT 0",
    },
    "semesters": {
        "registration_locked": "INTEGER NOT NULL DEFAULT 0",
    },
}

USER_PROFILES_DDL = """
CREATE TABLE IF NOT EXISTS user_profiles (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    chip_card_number       TEXT,
    student_number         TEXT,
    study_number           TEXT,
    birth_date             TEXT,
    place_of_birth         TEXT,
    personal_id_number     TEXT,
    id_card_number         TEXT,
    passport_number        TEXT,
    citizenship            TEXT,
    marital_status         TEXT,
    health_status          TEXT,
    permanent_address      TEXT,
    correspondence_address TEXT,
    phone                  TEXT,
    email                  TEXT,
    created_at             DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at             DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

_USER_PROFILE_ENCRYPTED_COLS = (
    "chip_card_number",
    "student_number",
    "study_number",
    "birth_date",
    "place_of_birth",
    "personal_id_number",
    "id_card_number",
    "passport_number",
    "citizenship",
    "marital_status",
    "health_status",
    "permanent_address",
    "correspondence_address",
    "phone",
    "email",
)


def _encrypt_legacy_user_profile_pii():
    """Ensures every non-null field in user_profiles is stored as Fernet gAAAAAB ciphertext."""
    cols_sql = ", ".join(["id"] + list(_USER_PROFILE_ENCRYPTED_COLS))
    rows = db.session.execute(text(f"SELECT {cols_sql} FROM user_profiles")).mappings().all()
    updated_rows = 0
    for row in rows:
        updates = {}
        for col in _USER_PROFILE_ENCRYPTED_COLS:
            val = row.get(col)
            if val is not None and not str(val).startswith("gAAAAAB"):
                updates[col] = crypto_manager.encrypt(str(val))
        if updates:
            set_clause = ", ".join(f"{col} = :{col}" for col in updates)
            updates["row_id"] = row["id"]
            db.session.execute(text(f"UPDATE user_profiles SET {set_clause} WHERE id = :row_id"), updates)
            updated_rows += 1
    if updated_rows:
        db.session.commit()
        logger.info("[migrations] Encrypted legacy plaintext PII across %d user_profiles rows.", updated_rows)


def ensure_schema_redundancy(app):
    """
    Idempotent schema validation & migration runner.
    Fires during application startup to self-heal any missing tables or columns.
    """
    with app.app_context():
        try:
            _create_auto_backup(app)

            db.session.execute(text(USER_PROFILES_DDL))
            db.session.commit()

            connection = db.engine.connect()
            inspector = inspect(db.engine)
            existing_tables = set(inspector.get_table_names())

            columns_added = 0
            for table_name, columns in REQUIRED_SCHEMA_COLUMNS.items():
                if table_name not in existing_tables:
                    continue

                existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
                for col_name, col_def in columns.items():
                    if col_name not in existing_cols:
                        logger.warning(
                            "[migrations] Schema drift detected: missing column '%s' on table '%s'. Applying self-healing ALTER TABLE.",
                            col_name, table_name,
                        )
                        alter_stmt = text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def};")
                        connection.execute(alter_stmt)
                        connection.commit()
                        if table_name == "semesters" and col_name == "registration_locked":
                            connection.execute(text("UPDATE semesters SET registration_locked = 1 WHERE is_active = 1;"))
                            connection.commit()
                        columns_added += 1

            connection.close()
            if columns_added > 0:
                logger.info("[migrations] Redundancy self-healing complete: %d columns added.", columns_added)
            else:
                logger.info("[migrations] Schema redundancy verified: all tables and columns intact.")

            _encrypt_legacy_user_profile_pii()
            _ensure_baseline_abac_scopes()

        except Exception as exc:
            logger.error("[migrations] Schema redundancy check encountered an error: %s", exc)
            db.session.rollback()


def _ensure_baseline_abac_scopes():
    """Ensure baseline institutional ABAC scopes exist for key roles so authorization matrix is populated."""
    try:
        from modules.iam.models import User, UserScope
        if UserScope.query.count() < 5:
            admin_u = User.query.filter_by(institutional_id="ADM001").first()
            admin_id = admin_u.id if admin_u else 1

            seed_scopes = [
                ("ADM001", "SCHOOL", "ALL", "Superuser root institutional authorization scope"),
                ("AO001", "SCHOOL", "ALL", "Academic Study Office campus-wide authorization scope"),
                ("FAC101", "DEPARTMENT", "KPI", "Department of Computers and Informatics (KPI) faculty scope"),
                ("FAC102", "DEPARTMENT", "KPI", "Department of Computers and Informatics (KPI) faculty scope"),
                ("FAC103", "DEPARTMENT", "KPI", "Department of Computers and Informatics (KPI) professorial scope"),
                ("FAC104", "DEPARTMENT", "KPI", "Department of Computers and Informatics (KPI) associate professor scope"),
                ("FAC105", "DEPARTMENT", "KPI", "Department of Computers and Informatics (KPI) assistant professor scope"),
                ("FAC106", "DEPARTMENT", "KPI", "Department of Computers and Informatics (KPI) associate professor scope"),
                ("FAC107", "COURSE", "23INF501", "Course instructor & evaluator scope for Computer Networks"),
                ("FAC108", "COURSE", "23INF502", "Course instructor & evaluator scope for Operating Systems"),
                ("23INF001", "COURSE", "23INF501", "Enrolled course access & lab submission scope"),
                ("23INF002", "COURSE", "23INF501", "Enrolled course access & lab submission scope"),
            ]

            for inst_id, stype, sval, reason in seed_scopes:
                u = User.query.filter_by(institutional_id=inst_id).first()
                if u:
                    exists = UserScope.query.filter_by(user_id=u.id, scope_type=stype, scope_value=sval).first()
                    if not exists:
                        s = UserScope(
                            user_id=u.id,
                            scope_type=stype,
                            scope_value=sval,
                            granted_by=admin_id,
                            reason=reason,
                        )
                        db.session.add(s)
            db.session.commit()
            logger.info("[migrations] Baseline institutional ABAC scopes ensured.")
    except Exception as e:
        logger.warning("[migrations] Could not seed baseline ABAC scopes: %s", e)
        db.session.rollback()


def _create_auto_backup(app):
    """Creates a rotating auto-backup of the SQLite database file with 0o600 permissions."""
    db_uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if not db_uri.startswith("sqlite:///"):
        return

    db_path = db_uri.replace("sqlite:///", "")
    if os.path.exists(db_path) and os.path.getsize(db_path) > 0:
        backup_path = f"{db_path}.auto_backup"
        try:
            should_backup = True
            if os.path.exists(backup_path):
                mtime = os.path.getmtime(backup_path)
                import time
                if (time.time() - mtime) < 3600:
                    should_backup = False

            if should_backup:
                shutil.copy2(db_path, backup_path)
                try:
                    os.chmod(backup_path, 0o600)
                except OSError:
                    pass
                logger.info("[migrations] Rotating database auto-backup refreshed at %s", backup_path)
        except Exception as exc:
            logger.warning("[migrations] Could not create database auto-backup: %s", exc)
