"""
backend/core/database.py
SQLAlchemy initialisation with SQLite WAL + foreign-key pragma listeners.
"""
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event, text

db = SQLAlchemy()


def _set_sqlite_pragmas(dbapi_connection, _connection_record):
    """
    Fire on every new SQLite connection to guarantee:
    - WAL mode      → safe concurrent reads while writing
    - Foreign keys  → referential integrity enforcement
    - Busy timeout  → retry instead of immediately failing on SQLITE_BUSY
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.close()


def init_db(app):
    """Bind SQLAlchemy to the Flask app and register pragma listeners."""
    db.init_app(app)
    with app.app_context():
        # Register the pragma listener on the underlying engine
        event.listen(db.engine, "connect", _set_sqlite_pragmas)
    return db
