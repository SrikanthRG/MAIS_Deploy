"""
backend/tests/conftest.py
Shared pytest fixtures and AuthClient test harness for MAIS test suite.
Provisions isolated temporary SQLite WAL databases per test session/function,
applies 01_schema.sql DDL triggers, seeds institutional baseline data,
and provides authenticated clients with automatic CSRF and 2-step TOTP MFA.
"""
import sys
import os

sys.path.insert(0, "/app")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import tempfile
import sqlite3
import shutil
import pytest
import pyotp

from app import create_app
from config import Config
from core.database import db
from core.seeder import seed_database
from core.crypto import crypto_manager
from modules.iam.models import User

DEV_ADMIN_MFA_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
DEV_AO_MFA_SECRET    = "KRSXG5CTMVRXEZLUKRSXG5CTMVRXEZLU"


class AuthClient:
    """Wrapper around Flask test client with auto-CSRF and 2-step TOTP MFA support."""

    def __init__(self, app, email: str, password: str = "Mais@2026", mfa_secret: str | None = None):
        self.app = app
        self.client = app.test_client()
        self.email = email
        self.password = password
        self.mfa_secret = mfa_secret
        self.csrf_token = None
        self.user_data = None
        self.session_id = None
        self.login()

    def login(self):
        login_res = self.client.post("/api/iam/auth/login", json={
            "identifier": self.email,
            "password": self.password,
        })
        assert login_res.status_code == 200, f"Login failed for {self.email}: {login_res.get_data(as_text=True)}"
        data = login_res.get_json() or {}

        if data.get("mfa_required"):
            challenge_token = data.get("mfa_challenge_token")
            secret = self.mfa_secret
            if not secret:
                if "admin" in self.email:
                    secret = DEV_ADMIN_MFA_SECRET
                elif "office" in self.email or "coe" in self.email:
                    secret = DEV_AO_MFA_SECRET
                else:
                    with self.app.app_context():
                        u = User.query.filter_by(email=self.email).first()
                        if u and u.mfa_secret_enc:
                            secret = crypto_manager.decrypt(u.mfa_secret_enc) if u.mfa_secret_enc.startswith("gAAAAA") else u.mfa_secret_enc

            assert secret, f"MFA secret required for {self.email}"
            totp_code = pyotp.TOTP(secret).now()
            mfa_res = self.client.post("/api/iam/auth/mfa/verify", json={
                "mfa_challenge_token": challenge_token,
                "totp_code": totp_code,
            })
            assert mfa_res.status_code == 200, f"MFA verification failed for {self.email}: {mfa_res.get_data(as_text=True)}"
            self.user_data = mfa_res.get_json()
        else:
            self.user_data = data

        self.session_id = self.user_data.get("session_id")
        self._refresh_csrf()

    def _refresh_csrf(self):
        cookie = self.client.get_cookie("mais_csrf_token")
        if cookie:
            self.csrf_token = cookie.value

    def request(self, method: str, url: str, include_csrf: bool = True, headers: dict | None = None, **kwargs):
        headers = dict(headers or {})
        self._refresh_csrf()
        if include_csrf and method.upper() in ("POST", "PUT", "PATCH", "DELETE"):
            if self.csrf_token:
                headers["X-CSRF-Token"] = self.csrf_token
        return self.client.open(url, method=method, headers=headers, **kwargs)

    def get(self, url: str, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url: str, include_csrf: bool = True, **kwargs):
        return self.request("POST", url, include_csrf=include_csrf, **kwargs)

    def put(self, url: str, include_csrf: bool = True, **kwargs):
        return self.request("PUT", url, include_csrf=include_csrf, **kwargs)

    def patch(self, url: str, include_csrf: bool = True, **kwargs):
        return self.request("PATCH", url, include_csrf=include_csrf, **kwargs)

    def delete(self, url: str, include_csrf: bool = True, **kwargs):
        return self.request("DELETE", url, include_csrf=include_csrf, **kwargs)


def _find_schema_sql():
    candidates = [
        "/app/init_sql/01_schema.sql",
        "/app/data/01_schema.sql",
        os.path.join(os.path.dirname(__file__), "..", "init_sql", "01_schema.sql"),
        os.path.join(os.path.dirname(__file__), "..", "..", "data", "01_schema.sql"),
        os.path.join(os.getcwd(), "data", "01_schema.sql"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return os.path.abspath(p)
    raise FileNotFoundError("Could not locate 01_schema.sql")


@pytest.fixture(scope="function")
def app():
    """Provisions a fresh temporary SQLite WAL DB with DDL triggers and seeded institutional data."""
    tmp_file = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
    db_path = tmp_file.name
    tmp_file.close()
    syllabi_dir = tempfile.mkdtemp(prefix="mais_syllabi_")

    schema_sql_path = _find_schema_sql()

    # Initialize SQLite with WAL mode, foreign keys, and triggers from 01_schema.sql
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    with open(schema_sql_path, "r", encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    conn.close()

    class TestConfig(Config):
        TESTING = True
        DATABASE_PATH = db_path
        DATA_DIR = os.path.dirname(os.path.abspath(db_path))
        SYLLABI_DIR = syllabi_dir
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path}"
        RATELIMIT_ENABLED = False
        RATELIMIT_STORAGE_URI = "memory://"
        RATELIMIT_STORAGE_OPTIONS = {}
        COOKIE_SECURE = False
        STRICT_PRODUCTION_SECRETS = False
        MAX_ACTIVE_SESSIONS_PER_USER = 3
        SESSION_IDLE_TIMEOUT_MINUTES = 30
        ENABLE_MFA = True

    test_app = create_app(TestConfig)

    with test_app.app_context():
        seed_database(test_app)

    yield test_app

    # Cleanup temporary SQLite database and WAL artifacts
    with test_app.app_context():
        db.session.remove()
        db.engine.dispose()

    for p in [db_path, f"{db_path}-wal", f"{db_path}-shm"]:
        if os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass
    shutil.rmtree(syllabi_dir, ignore_errors=True)


@pytest.fixture(scope="function")
def client(app):
    """Raw unauthenticated Flask test client."""
    return app.test_client()


@pytest.fixture(scope="function")
def student_a_client(app):
    """Student Martin (23INF001)."""
    return AuthClient(app, "martin.horvath@student.tuke.sk", "Mais@2026")


@pytest.fixture(scope="function")
def student_b_client(app):
    """Student Elena (23INF002)."""
    return AuthClient(app, "elena.tothova@student.tuke.sk", "Mais@2026")


@pytest.fixture(scope="function")
def lecturer_a_client(app):
    """Lecturer doc. Novák (FAC101 - CS)."""
    return AuthClient(app, "doc.novak@tuke.sk", "Mais@2026")


@pytest.fixture(scope="function")
def lecturer_b_client(app):
    """Lecturer Ing. Kováč (FAC102 - CS)."""
    return AuthClient(app, "ing.kovac@tuke.sk", "Mais@2026")


@pytest.fixture(scope="function")
def ao_client(app):
    """Academic Office Study Office (office@tuke.sk)."""
    return AuthClient(app, "office@tuke.sk", "Mais@2026", mfa_secret=DEV_AO_MFA_SECRET)


@pytest.fixture(scope="function")
def admin_client(app):
    """ID Administrator (admin@tuke.sk)."""
    return AuthClient(app, "admin@tuke.sk", "Mais@2026", mfa_secret=DEV_ADMIN_MFA_SECRET)
