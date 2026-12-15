"""
backend/core/crypto.py
Field-level PII Encryption at Rest and Sensitive Data Masking.
Uses cryptography.fernet.Fernet with SQLAlchemy TypeDecorator.
"""
import os
import base64
import logging
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from sqlalchemy.types import TypeDecorator, Text

logger = logging.getLogger(__name__)

# Deterministic salt for non-production key derivation
_DEV_KDF_SALT = b"mais_deterministic_salt_2026_tuke"


class CryptoManager:
    """
    Manages symmetric encryption and decryption for PII and sensitive data
    using Fernet (AES-128-CBC + HMAC-SHA256).
    """
    _instance = None

    def __init__(self, key: str | bytes | None = None):
        self._fernet = None
        self._init_fernet(key)

    def _init_fernet(self, key: str | bytes | None = None):
        raw_key = key or os.getenv("PII_ENCRYPTION_KEY") or os.getenv("FIELD_ENCRYPTION_KEY", "")
        flask_env = os.getenv("FLASK_ENV", "development").lower()

        if raw_key:
            if isinstance(raw_key, str):
                raw_bytes = raw_key.strip().encode("utf-8")
            else:
                raw_bytes = raw_key
            self._fernet = Fernet(raw_bytes)
        else:
            if flask_env == "production":
                raise RuntimeError(
                    "PII_ENCRYPTION_KEY must be set explicitly in production. "
                    "Generate with: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
                )
            # In development/testing: deterministically derive Fernet key from SECRET_KEY
            secret = os.getenv("SECRET_KEY", "dev-change-me-in-production-32-bytes-min").encode("utf-8")
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=_DEV_KDF_SALT,
                iterations=100_000,
            )
            derived_key = base64.urlsafe_b64encode(kdf.derive(secret))
            self._fernet = Fernet(derived_key)
            logger.debug("[crypto] Derived deterministic development Fernet key from SECRET_KEY")

    def encrypt(self, plaintext: str | None) -> str | None:
        """Encrypts plaintext string and returns a base64 Fernet token string."""
        if plaintext is None:
            return None
        if not isinstance(plaintext, str):
            plaintext = str(plaintext)
        token = self._fernet.encrypt(plaintext.encode("utf-8"))
        return token.decode("utf-8")

    def decrypt(self, ciphertext: str | None) -> str | None:
        """Decrypts a base64 Fernet token string back to plaintext."""
        if ciphertext is None:
            return None
        if not isinstance(ciphertext, str):
            ciphertext = str(ciphertext)
        try:
            decrypted = self._fernet.decrypt(ciphertext.encode("utf-8"))
            return decrypted.decode("utf-8")
        except InvalidToken:
            logger.warning("[crypto] Decryption failed: invalid Fernet token")
            raise

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance


# Singleton instance used by TypeDecorator and application
crypto_manager = CryptoManager.get_instance()


class EncryptedString(TypeDecorator):
    """
    SQLAlchemy TypeDecorator wrapping Text.
    Automatically encrypts string values on bind (INSERT/UPDATE)
    and decrypts them on result (SELECT).
    """
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return crypto_manager.encrypt(str(value))

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return crypto_manager.decrypt(value)


def mask_sensitive(value: str | None, visible_tail: int = 4) -> str:
    """
    Masks sensitive values for logs, audits, and safe API responses.
    Examples:
        "23INF001" -> "****F001"
        "student@tuke.sk" -> "s***@tuke.sk"
        "12" -> "**"
    """
    if not value:
        return ""
    val_str = str(value)

    if "@" in val_str:
        user_part, domain_part = val_str.split("@", 1)
        if len(user_part) <= 1:
            masked_user = "***"
        else:
            masked_user = user_part[0] + "***"
        return f"{masked_user}@{domain_part}"

    if len(val_str) <= visible_tail:
        return "*" * len(val_str)

    prefix_len = len(val_str) - visible_tail
    return ("*" * prefix_len) + val_str[-visible_tail:]
