"""
backend/config.py
Centralised environment configuration, feature flags, secret validation,
and maintenance toggles for the Modular Academic Information System (MAIS).
Configured for TUKE KPI Student PaaS (Coolify) single-file Compose deployment.
"""
import os
import base64
import hashlib
import logging
from dotenv import load_dotenv

load_dotenv()

_logger = logging.getLogger("config")

_PLACEHOLDER_SECRETS = {
    "",
    "dev-change-me-in-production-32-bytes-min",
    "mais-fallback-secret-key-32-bytes",
    "changeme",
}


def _derive_fernet_key(secret: str) -> bytes:
    """Derive a deterministic 32-byte Fernet key from SECRET_KEY (dev only)."""
    digest = hashlib.sha256(secret.encode()).digest()
    return base64.urlsafe_b64encode(digest)


def validate_startup_secrets(
    secret_key: str,
    raw_pii_key: str,
    flask_env: str,
    strict_production_secrets: bool,
) -> None:
    """
    Validates cryptographic secret hygiene at startup.
    - When STRICT_PRODUCTION_SECRETS=true, refuses to boot if default/placeholder
      SECRET_KEY or empty/placeholder PII/FIELD encryption keys are used.
    - In dev/evaluation mode, emits a clear warning while allowing sandbox boot.
    """
    weak_secret = (secret_key or "").strip() in _PLACEHOLDER_SECRETS or len((secret_key or "").strip()) < 16
    weak_enc_key = (raw_pii_key or "").strip() in _PLACEHOLDER_SECRETS

    if strict_production_secrets and (weak_secret or weak_enc_key):
        raise RuntimeError(
            "STRICT_PRODUCTION_SECRETS=true refuses startup with default/placeholder "
            "SECRET_KEY or missing PII_ENCRYPTION_KEY/FIELD_ENCRYPTION_KEY."
        )

    if weak_secret or weak_enc_key:
        _logger.warning(
            "[SECURITY WARNING] Placeholder or auto-derived dev cryptographic secrets detected "
            "(FLASK_ENV=%s, STRICT_PRODUCTION_SECRETS=%s). Rotate SECRET_KEY and "
            "PII_ENCRYPTION_KEY before production deployment.",
            flask_env,
            strict_production_secrets,
        )


class Config:
    # ── Flask core ────────────────────────────────────────────────────────────
    ENV = os.getenv("FLASK_ENV", "production")
    SECRET_KEY = os.getenv("SECRET_KEY", "")
    STRICT_PRODUCTION_SECRETS = os.getenv("STRICT_PRODUCTION_SECRETS", "true").lower() in ("true", "1", "yes")
    DEBUG = ENV == "development"
    TESTING = False

    # Number of upstream reverse proxy hops (Coolify Traefik -> Apache -> Flask = 2)
    PROXY_HOPS = int(os.getenv("PROXY_HOPS", "2"))

    # ── Cookie & CORS Policy ──────────────────────────────────────────────────
    COOKIE_SECURE = os.getenv(
        "COOKIE_SECURE",
        "true" if ENV == "production" else "false",
    ).lower() in ("true", "1", "yes")
    _default_cors = [
        "https://localhost:18443",
        "https://127.0.0.1:18443",
        "http://localhost:18080",
        "http://127.0.0.1:18080",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    _raw_cors = os.getenv("CORS_ORIGINS", "")
    CORS_ORIGINS = (
        [o.strip() for o in _raw_cors.split(",") if o.strip()]
        if _raw_cors.strip()
        else _default_cors
    )

    # ── Database & Storage ───────────────────────────────────────────────────
    _repo_data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
    _default_db_path = "/app/data/mais.sqlite" if os.path.exists("/app/data") else os.path.join(_repo_data_dir, "mais.sqlite")
    DATABASE_PATH = os.getenv("DATABASE_PATH", _default_db_path)
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{DATABASE_PATH}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    DATA_DIR = os.path.dirname(os.path.abspath(DATABASE_PATH))
    DEFAULT_SYLLABI_DIR = "/app/data/syllabi" if os.path.exists("/app/data") else os.path.abspath(os.path.join(DATA_DIR, "syllabi"))
    SYLLABI_DIR = os.path.abspath(os.getenv("SYLLABI_DIR", DEFAULT_SYLLABI_DIR))
    MAX_CONTENT_LENGTH = 15 * 1024 * 1024  # 15 MB max upload

    # ── PII Encryption ────────────────────────────────────────────────────────
    # Supports PII_ENCRYPTION_KEY and FIELD_ENCRYPTION_KEY alias.
    _raw_pii_key = os.getenv("PII_ENCRYPTION_KEY") or os.getenv("FIELD_ENCRYPTION_KEY", "")
    validate_startup_secrets(SECRET_KEY, _raw_pii_key, ENV, STRICT_PRODUCTION_SECRETS)

    if _raw_pii_key:
        PII_ENCRYPTION_KEY: bytes = _raw_pii_key.strip().encode()
    else:
        if STRICT_PRODUCTION_SECRETS:
            raise RuntimeError(
                "PII_ENCRYPTION_KEY must be set explicitly when STRICT_PRODUCTION_SECRETS=true. "
                "Generate with: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
            )
        PII_ENCRYPTION_KEY = _derive_fernet_key(SECRET_KEY or "dev-change-me-in-production-32-bytes-min")

    # ── AI Engine (Ollama — defaults to compact gemma3:1b for shared PaaS) ────
    OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://ollama:11434")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma3:1b")
    AGENT_MAX_STEPS = int(os.getenv("AGENT_MAX_STEPS", "5"))

    # ── Business rules ────────────────────────────────────────────────────────
    WT_EXAM_MONTHS = [1, 2]
    ST_EXAM_MONTHS = [5, 6]
    ANNUAL_MAX_COURSES = 5
    DEGREE_TOTAL_CREDITS = 200
    COURSE_STANDARD_CREDITS = 20

    ATTENDANCE_THRESHOLD = float(os.getenv("ATTENDANCE_THRESHOLD", "75"))
    ATTENDANCE_EDIT_WINDOW_HOURS = int(os.getenv("ATTENDANCE_EDIT_WINDOW_HOURS", "24"))
    SESSION_IDLE_TIMEOUT_MINUTES = int(os.getenv("SESSION_IDLE_TIMEOUT_MINUTES", "30"))
    MAX_ACTIVE_SESSIONS_PER_USER = int(os.getenv("MAX_ACTIVE_SESSIONS_PER_USER", "3"))
    ENABLE_MFA = os.getenv("ENABLE_MFA", "true").lower() in ("true", "1", "yes")

    # ── Rate limiting (cross-worker shared Redis in containers) ───────────────
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "redis://redis:6379/0")
    RATELIMIT_STORAGE_OPTIONS = (
        {"socket_connect_timeout": 1, "socket_timeout": 1}
        if RATELIMIT_STORAGE_URI.startswith("redis")
        else {}
    )
    RATELIMIT_DEFAULT = "200 per minute"

    # ── Module maintenance flags ──────────────────────────────────────────────
    MODULE_IAM_MAINTENANCE = os.getenv("MODULE_IAM_MAINTENANCE", "false").lower() == "true"
    MODULE_ACADEMICS_MAINTENANCE = os.getenv("MODULE_ACADEMICS_MAINTENANCE", "false").lower() == "true"
    MODULE_EXAMS_MAINTENANCE = os.getenv("MODULE_EXAMS_MAINTENANCE", "false").lower() == "true"
    MODULE_FINANCE_MAINTENANCE = os.getenv("MODULE_FINANCE_MAINTENANCE", "false").lower() == "true"
    MODULE_AI_BOT_MAINTENANCE = os.getenv("MODULE_AI_BOT_MAINTENANCE", "false").lower() == "true"


class DevelopmentConfig(Config):
    DEBUG = True
    ENV = "development"


class TestingConfig(Config):
    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    ENABLE_MFA = True
    COOKIE_SECURE = False
    STRICT_PRODUCTION_SECRETS = False
    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_STORAGE_OPTIONS = {}


_config_map = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": Config,
}


def get_config():
    return _config_map.get(os.getenv("FLASK_ENV", "production"), Config)
