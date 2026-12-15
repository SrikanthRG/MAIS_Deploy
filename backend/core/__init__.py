"""backend/core/__init__.py"""
from .database import db, init_db
from .crypto import crypto_manager, CryptoManager, EncryptedString, mask_sensitive
from .module_registry import registry, ModuleStatus
from .errors import register_error_handlers
from .audit import record_audit, verify_audit_chain
from .security import (
    require_auth,
    public_endpoint,
    validate_password_strength,
    register_session_purge_hook,
    trigger_session_purge,
    register_default_deny_guard,
    generate_csrf_token,
    sign_session_id,
    unsign_session_id,
    is_cookie_secure,
    require_self_student,
    require_department_scope,
)

__all__ = [
    "db",
    "init_db",
    "crypto_manager",
    "CryptoManager",
    "EncryptedString",
    "mask_sensitive",
    "registry",
    "ModuleStatus",
    "register_error_handlers",
    "record_audit",
    "verify_audit_chain",
    "require_auth",
    "public_endpoint",
    "validate_password_strength",
    "register_session_purge_hook",
    "trigger_session_purge",
    "register_default_deny_guard",
    "generate_csrf_token",
    "sign_session_id",
    "unsign_session_id",
    "is_cookie_secure",
    "require_self_student",
    "require_department_scope",
]
