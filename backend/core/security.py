"""
backend/core/security.py
Zero-Trust Security Core for MAIS.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Password strength validation (min 8 chars, mixed case, digit, special char)
• Signed cookie session engine (URLSafeTimedSerializer) with idle timeouts & anomaly logging
• In-memory session purge registry (pub/sub hook for AI Bot and cache cleanup)
• CSRF double-submit cookie verification
• Global default-deny & strict Content-Type (415) guards on /api/*
• Dual-layer RBAC + ABAC authorization decorator (@require_auth)
• Canonical path containment & CSV formula-injection neutralization helpers
"""
import os
import re
import hmac
import secrets
import logging
from functools import wraps
from datetime import datetime

from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from flask import request, jsonify, g, current_app
from core.database import db
from core.audit import record_audit

logger = logging.getLogger("security")

# ── Session Purge Registry (Pub/Sub) ─────────────────────────────────────────
_SESSION_PURGE_HOOKS = []


def register_session_purge_hook(fn):
    """Register a callback fn(session_id: str) called when a session is revoked/purged."""
    if fn not in _SESSION_PURGE_HOOKS:
        _SESSION_PURGE_HOOKS.append(fn)
        logger.info("[security] Registered session purge hook: %s", fn.__name__)


def trigger_session_purge(session_id: str):
    """Invokes all registered purge hooks for the given session_id."""
    for fn in _SESSION_PURGE_HOOKS:
        try:
            fn(session_id)
        except Exception as exc:
            logger.error("[security] Error executing purge hook %s for session %s: %s", fn.__name__, session_id, exc)


# ── Password Policy ──────────────────────────────────────────────────────────
_SPECIAL_CHAR_RE = re.compile(r"[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>\/?]")


def validate_password_strength(password: str) -> tuple[bool, str | None]:
    """
    Enforces password complexity:
    - Minimum 8 characters
    - At least 1 uppercase letter
    - At least 1 lowercase letter
    - At least 1 digit
    - At least 1 special character
    """
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not any(c.isupper() for c in password):
        return False, "Password must contain at least one uppercase letter."
    if not any(c.islower() for c in password):
        return False, "Password must contain at least one lowercase letter."
    if not any(c.isdigit() for c in password):
        return False, "Password must contain at least one number."
    if not _SPECIAL_CHAR_RE.search(password):
        return False, "Password must contain at least one special character (!@#$%^&*...)."
    return True, None


# ── Path Traversal & CSV Formula Injection Helpers ───────────────────────────
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def resolve_safe_download_path(base_dir: str, relative_path: str) -> str:
    """
    Resolves relative_path inside base_dir and verifies canonical path containment.
    Raises PermissionError if traversal or escape outside base_dir is attempted.
    """
    if not relative_path or os.path.isabs(relative_path):
        raise PermissionError("PATH_TRAVERSAL_BLOCKED")
    base_real = os.path.realpath(base_dir)
    candidate_real = os.path.realpath(os.path.join(base_real, relative_path))
    if os.path.commonpath([base_real, candidate_real]) != base_real or candidate_real == base_real:
        raise PermissionError("PATH_TRAVERSAL_BLOCKED")
    return candidate_real


def sanitize_csv_cell(val):
    """Neutralizes spreadsheet formula-injection payloads (=, +, -, @, TAB, CR)."""
    if val is None or isinstance(val, (int, float, bool)):
        return val
    text_val = str(val)
    if text_val.startswith(_CSV_FORMULA_PREFIXES) or text_val.lstrip().startswith(_CSV_FORMULA_PREFIXES):
        return "'" + text_val
    return text_val


def sanitize_csv_rows(rows: list[dict]) -> list[dict]:
    """Sanitizes every string cell across a list of dictionary CSV rows."""
    return [{k: sanitize_csv_cell(v) for k, v in row.items()} for row in rows]


# ── Signed Cookie Session Engine ─────────────────────────────────────────────
def _get_serializer():
    secret = current_app.config.get("SECRET_KEY", "mais-fallback-secret-key-32-bytes")
    return URLSafeTimedSerializer(secret, salt="mais-session")


def sign_session_id(session_id: str) -> str:
    """Signs session_id into a URL-safe tamper-evident token."""
    return _get_serializer().dumps(session_id)


def unsign_session_id(signed_cookie: str, max_age_days: int = 7) -> str | None:
    """Unsigns and verifies signed cookie, returning raw session_id or None."""
    try:
        return _get_serializer().loads(signed_cookie, max_age=max_age_days * 86400)
    except (BadSignature, SignatureExpired) as exc:
        logger.debug("[security] Failed to unsign session cookie: %s", exc)
        return None


def is_cookie_secure() -> bool:
    """Returns True if Secure flag should be set on cookies."""
    val = current_app.config.get("COOKIE_SECURE", None)
    if val is not None:
        if isinstance(val, bool):
            return val
        return str(val).lower() in ("true", "1", "yes")
    return current_app.config.get("FLASK_ENV") == "production"


def get_client_ip(req=None) -> str:
    """Resolves normalized client IP honoring X-Forwarded-For / ProxyFix."""
    req = req or request
    forwarded = req.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return req.remote_addr or "127.0.0.1"


# ── CSRF Double-Submit Protection ────────────────────────────────────────────
def generate_csrf_token() -> str:
    """Generates a secure 32-byte hexadecimal CSRF token."""
    return secrets.token_hex(32)


def validate_csrf(req=None) -> bool:
    """Validates double-submit CSRF cookie against X-CSRF-Token header."""
    req = req or request
    header_val = req.headers.get("X-CSRF-Token", "").strip()
    cookie_val = req.cookies.get("mais_csrf_token", "").strip()
    if not header_val or not cookie_val:
        return False
    return hmac.compare_digest(header_val, cookie_val)


# ── Session Validation Engine ────────────────────────────────────────────────
def validate_request_session():
    """
    Validates signed cookie, checks user_sessions in DB, enforces idle timeout,
    logs IP/User-Agent anomalies, and binds user state to Flask g.
    Returns: (None, None) on success, or (json_response, status_code) on error.
    """
    from modules.iam.models import User, UserSession, UserScope

    cookie = request.cookies.get("mais_session")
    if not cookie:
        return jsonify(error="AUTHENTICATION_REQUIRED", message="Missing session cookie."), 401

    session_id = unsign_session_id(cookie)
    if not session_id:
        return jsonify(error="INVALID_SESSION", message="Session token signature invalid or expired."), 401

    session = UserSession.query.filter_by(session_id=session_id).first()
    if not session:
        return jsonify(error="SESSION_NOT_FOUND", message="Session does not exist."), 401

    if session.is_revoked:
        return jsonify(error="SESSION_REVOKED", message="This session has been revoked."), 401

    now = datetime.utcnow()
    if session.expires_at and session.expires_at < now:
        session.is_revoked = True
        session.revoked_at = now
        db.session.commit()
        trigger_session_purge(session_id)
        return jsonify(error="SESSION_EXPIRED", message="Session lifetime expired."), 401

    # Idle Timeout Enforcement
    idle_minutes = current_app.config.get("SESSION_IDLE_TIMEOUT_MINUTES", 30)
    max_idle_seconds = idle_minutes * 60
    if session.last_activity_at:
        idle_seconds = (now - session.last_activity_at).total_seconds()
        if idle_seconds > max_idle_seconds:
            logger.info("[security] Idle timeout exceeded (%.1fs > %ds) for session %s", idle_seconds, max_idle_seconds, session_id)
            session.is_revoked = True
            session.revoked_at = now
            trigger_session_purge(session_id)
            db.session.commit()
            return jsonify(error="SESSION_IDLE_TIMEOUT", message=f"Session idle timeout ({idle_minutes}m) exceeded."), 401

    # Detect mid-session IP or User-Agent change (audit without interrupting seamless roaming)
    current_ip = get_client_ip(request)
    current_ua = (request.headers.get("User-Agent") or "Unknown")[:500]
    ip_changed = bool(session.ip_address and current_ip and session.ip_address != current_ip)
    ua_changed = bool(session.user_agent and current_ua and session.user_agent != "Unknown" and session.user_agent != current_ua)

    if ip_changed or ua_changed:
        logger.warning(
            "[security] Session context anomaly for session %s (user=%s): ip %s->%s, ua_changed=%s",
            session_id[:12], session.user_id, session.ip_address, current_ip, ua_changed,
        )
        record_audit(
            action_type="SESSION_CONTEXT_ANOMALY",
            target_entity="SESSION",
            target_entity_id=session.session_id,
            before_state={"ip_address": session.ip_address, "user_agent": session.user_agent},
            after_state={"ip_address": current_ip, "user_agent": current_ua},
            reason="Client IP address or User-Agent changed mid-session",
            actor_user_id=session.user_id,
            actor_role=session.role_name,
            source_ip=current_ip,
        )
        session.ip_address = current_ip
        session.user_agent = current_ua

    # Active session verified: update activity timestamp
    session.last_activity_at = now
    db.session.commit()

    user = User.query.get(session.user_id)
    if not user or not user.is_active:
        return jsonify(error="ACCOUNT_INACTIVE", message="User account is deactivated."), 401

    # Bind request context state
    g.current_user = user
    g.current_user_id = user.id
    g.current_role = session.role_name
    g.current_session_id = session.session_id

    # Active ABAC scopes
    g.user_scopes = UserScope.query.filter(
        UserScope.user_id == user.id,
        (UserScope.expires_at == None) | (UserScope.expires_at > now)
    ).all()

    return None, None


# ── Decorators ───────────────────────────────────────────────────────────────
def public_endpoint(fn):
    """Marks an endpoint as publicly accessible, satisfying default-deny without auth."""
    fn._mais_auth_configured = True
    fn._mais_is_public = True

    @wraps(fn)
    def wrapper(*args, **kwargs):
        return fn(*args, **kwargs)
    wrapper._mais_auth_configured = True
    wrapper._mais_is_public = True
    return wrapper


def require_auth(roles: list[str] | None = None, abac_check=None):
    """
    Dual-layer RBAC + ABAC access control decorator.
    - Validates session & CSRF for state-changing HTTP methods
    - Enforces role membership in allowed roles
    - Executes optional abac_check predicate: abac_check(user, scopes, request, kwargs)
    """
    allowed_roles = [r.upper() for r in (roles or [])]

    def decorator(fn):
        fn._mais_auth_configured = True
        fn._mais_roles = allowed_roles
        fn._mais_abac_check = abac_check

        @wraps(fn)
        def wrapper(*args, **kwargs):
            # 1. Session authentication
            err_resp, err_code = validate_request_session()
            if err_resp:
                return err_resp, err_code

            # 2. CSRF validation for state-changing HTTP verbs
            if request.method in ("POST", "PUT", "PATCH", "DELETE"):
                if not validate_csrf(request):
                    logger.warning("[security] CSRF validation failed on %s %s from IP %s", request.method, request.path, request.remote_addr)
                    return jsonify(error="CSRF_VALIDATION_FAILED", message="Missing or mismatched CSRF token header."), 403

            # 3. RBAC validation
            if allowed_roles and g.current_role not in allowed_roles:
                logger.warning("[security] RBAC Denied: User %s (Role %s) attempted %s (Requires %s)", g.current_user_id, g.current_role, request.path, allowed_roles)
                record_audit(
                    action_type="UNAUTHORIZED_ROLE_ACCESS",
                    target_entity="ENDPOINT",
                    target_entity_id=request.path,
                    reason=f"Role '{g.current_role}' not permitted. Required: {allowed_roles}",
                )
                db.session.commit()
                return jsonify(error="UNAUTHORIZED_ROLE_ACCESS", message=f"Role '{g.current_role}' is not authorized for this resource."), 403

            # 4. ABAC validation
            if abac_check is not None:
                passed = abac_check(g.current_user, g.user_scopes, request, kwargs)
                if not passed:
                    logger.warning("[security] ABAC Denied: User %s failed scope check for %s", g.current_user_id, request.path)
                    record_audit(
                        action_type="UNAUTHORIZED_SCOPE_ACCESS",
                        target_entity="ENDPOINT",
                        target_entity_id=request.path,
                        reason="ABAC attribute predicate failed",
                    )
                    db.session.commit()
                    return jsonify(error="UNAUTHORIZED_SCOPE_ACCESS", message="Access denied by attribute-based scope policy."), 403

            return fn(*args, **kwargs)

        wrapper._mais_auth_configured = True
        wrapper._mais_roles = allowed_roles
        wrapper._mais_abac_check = abac_check
        return wrapper
    return decorator


# ── Reusable ABAC Predicates ─────────────────────────────────────────────────
def require_self_student(user, scopes, req, kwargs):
    """
    Ensures that a STUDENT can only query or operate on their own data.
    If the user is not a student (e.g. LECTURER or ADMIN), passes by default.
    """
    if user.role.name != "STUDENT":
        return True

    target_user_id = kwargs.get("user_id") or req.args.get("user_id")
    target_student_id = kwargs.get("student_id") or req.args.get("student_id")

    if target_user_id is not None:
        if str(user.id) != str(target_user_id):
            return False

    if target_student_id is not None and hasattr(user, "student_profile") and user.student_profile:
        if str(user.student_profile.id) != str(target_student_id):
            return False

    return True


def require_department_scope(user, scopes, req, kwargs):
    """
    Ensures the user has an active DEPARTMENT scope matching the target department,
    or a global SCHOOL scope of 'ALL'.
    """
    if user.role.name == "ID_ADMIN":
        return True

    target_dept_id = kwargs.get("department_id") or req.args.get("department_id")
    target_dept_code = kwargs.get("dept_code") or req.args.get("dept_code")

    for s in scopes:
        if s.scope_type == "SCHOOL" and s.scope_value.upper() == "ALL":
            return True
        if target_dept_id and s.scope_type == "DEPARTMENT" and s.scope_value == str(target_dept_id):
            return True
        if target_dept_code and s.scope_type == "DEPARTMENT" and s.scope_value.upper() == str(target_dept_code).upper():
            return True

    return False


# ── Global Default-Deny & Strict Content-Type Guards ─────────────────────────
_MULTIPART_UPLOAD_PATHS = (
    "/api/iam/users/bulk-onboard",
    "/api/iam/users/bulk-import",
)
_MULTIPART_UPLOAD_SUFFIXES = (
    "/syllabus",
)


def register_default_deny_guard(app):
    """
    Registers global before_request hooks ensuring:
    1. Every route under /api/* has explicitly configured security (@require_auth or @public_endpoint).
    2. State-changing JSON API endpoints reject non-JSON payloads with 415 Unsupported Media Type.
    """
    @app.before_request
    def default_deny_check():
        if not request.path.startswith("/api/"):
            return None

        if request.method == "OPTIONS":
            return None

        endpoint = request.endpoint
        if not endpoint:
            if request.path.startswith("/api/agent/") or request.path == "/api/chat/navigate":
                return jsonify(error="NOT_FOUND", message="Legacy agent endpoint has been removed."), 404
            logger.warning("[security] Default-deny: No matched endpoint for path %s", request.path)
            return jsonify(error="DEFAULT_DENY_ENDPOINT", message="Endpoint not found or route unmapped."), 403

        view_func = app.view_functions.get(endpoint)
        if not view_func:
            logger.warning("[security] Default-deny: No view function for endpoint %s", endpoint)
            return jsonify(error="DEFAULT_DENY_ENDPOINT", message="No view handler found."), 403

        if not getattr(view_func, "_mais_auth_configured", False):
            logger.error("[security] DEFAULT-DENY VIOLATION: Endpoint '%s' (%s) missing auth decorator!", endpoint, request.path)
            return jsonify(
                error="DEFAULT_DENY_ENDPOINT",
                message=f"Endpoint '{endpoint}' has not been configured with an explicit security decorator."
            ), 403

        # Enforce strict Content-Type: application/json on POST/PUT/PATCH JSON endpoints
        if request.method in ("POST", "PUT", "PATCH"):
            is_upload = (
                request.path in _MULTIPART_UPLOAD_PATHS
                or any(request.path.endswith(sfx) for sfx in _MULTIPART_UPLOAD_SUFFIXES)
            )
            if is_upload:
                return None

            has_body = (request.content_length or 0) > 0
            explicit_ctype = (request.content_type or "").strip()
            if (has_body or explicit_ctype) and not request.is_json:
                return jsonify(
                    error="UNSUPPORTED_MEDIA_TYPE",
                    message="Content-Type must be application/json.",
                ), 415

        return None

    logger.info("[security] Default-deny & strict Content-Type guards active for /api/*")
