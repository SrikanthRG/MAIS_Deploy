from datetime import datetime
"""
backend/modules/iam/routes.py
Module 1: Identity & Access Management (IAM) API Routes.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Endpoints:
A. /auth/*           - Login, MFA verification, logout, me, MFA setup
B. /users/*          - ID Admin Tab 1: User Directory & Bulk Onboarding
C. /users/.../scopes - ID Admin Tab 2: Role & ABAC Scope Matrix
D. /sessions, /audit - ID Admin Tab 3: Session Force-Revocation & Audit Trail
E. /system/*         - ID Admin Tab 4: System Health, SQLite WAL Backup & Settings
"""
import logging
from flask import Blueprint, request, jsonify, g, make_response, Response

from core.security import (
    require_auth,
    public_endpoint,
    sign_session_id,
    is_cookie_secure,
)
from core.database import db
from core.audit import verify_audit_chain, record_audit
from core.limiter import limiter
from modules.iam.services import (
    AuthService,
    UserManagementService,
    RoleAccessService,
    SessionAuditService,
    SystemHealthService,
    PERMITTED_NAVIGATION,
)

logger = logging.getLogger("iam.routes")
blueprint = Blueprint("iam", __name__)


def _set_auth_cookies(response, session_id: str, csrf_token: str):
    """Sets secure HttpOnly session cookie and readable CSRF double-submit cookie."""
    signed_session = sign_session_id(session_id)
    secure_flag = is_cookie_secure()

    # Session cookie: HttpOnly, Strict
    response.set_cookie(
        "mais_session",
        signed_session,
        httponly=True,
        samesite="Strict",
        secure=secure_flag,
        path="/",
        max_age=86400,
    )
    # CSRF cookie: readable by frontend JS for X-CSRF-Token header
    response.set_cookie(
        "mais_csrf_token",
        csrf_token,
        httponly=False,
        samesite="Strict",
        secure=secure_flag,
        path="/",
        max_age=86400,
    )
    return response


def _clear_auth_cookies(response):
    response.delete_cookie("mais_session", path="/")
    response.delete_cookie("mais_csrf_token", path="/")
    return response


# ── Status ───────────────────────────────────────────────────────────────────
@blueprint.get("/status")
@public_endpoint
def iam_status():
    return jsonify(module="iam", status="ONLINE", message="IAM service online.")


# ─────────────────────────────────────────────────────────────────────────────
# A. Authentication, MFA & Session Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.post("/auth/login")
@public_endpoint
@limiter.limit("10 per minute")
def login():
    """Authenticates user with email/institutional_id + Bcrypt password."""
    data = request.get_json(silent=True) or {}
    identifier = data.get("identifier")
    password = data.get("password")

    ip_addr = request.headers.get("X-Forwarded-For", request.remote_addr or "127.0.0.1")
    if "," in ip_addr:
        ip_addr = ip_addr.split(",")[0].strip()
    user_agent = request.headers.get("User-Agent", "Unknown")

    try:
        result = AuthService.login(identifier, password, ip_addr, user_agent)
    except ValueError as val_err:
        return jsonify(error="INVALID_REQUEST", message=str(val_err)), 400
    except PermissionError as perm_err:
        return jsonify(error="AUTHENTICATION_FAILED", message=str(perm_err)), 401

    if result.get("mfa_required"):
        return jsonify(result), 200

    resp = make_response(jsonify(result), 200)
    return _set_auth_cookies(resp, result["session_id"], result["csrf_token"])


@blueprint.post("/auth/mfa/verify")
@public_endpoint
@limiter.limit("10 per minute")
def verify_mfa():
    """Completes 2FA login challenge with time-based OTP."""
    data = request.get_json(silent=True) or {}
    challenge_token = data.get("mfa_challenge_token")
    totp_code = data.get("totp_code")

    ip_addr = request.headers.get("X-Forwarded-For", request.remote_addr or "127.0.0.1")
    if "," in ip_addr:
        ip_addr = ip_addr.split(",")[0].strip()
    user_agent = request.headers.get("User-Agent", "Unknown")

    try:
        result = AuthService.verify_mfa(challenge_token, totp_code, ip_addr, user_agent)
    except ValueError as val_err:
        return jsonify(error="INVALID_REQUEST", message=str(val_err)), 400
    except PermissionError as perm_err:
        return jsonify(error="MFA_FAILED", message=str(perm_err)), 401

    resp = make_response(jsonify(result), 200)
    return _set_auth_cookies(resp, result["session_id"], result["csrf_token"])


@blueprint.post("/auth/logout")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
def logout():
    """Revokes active server-side session, triggers purge hooks, clears cookies."""
    AuthService.logout(g.current_session_id, g.current_user_id)
    resp = make_response(jsonify(message="LOGGED_OUT"), 200)
    return _clear_auth_cookies(resp)


@blueprint.post("/auth/change-password")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN", "ADMIN"])
def change_password():
    """Allows an authenticated user (student, lecturer, admin) to change their password."""
    data = request.get_json(silent=True) or {}
    current_password = data.get("current_password")
    new_password = data.get("new_password")
    confirm_password = data.get("confirm_password")

    if not current_password or not new_password:
        return jsonify(error="INVALID_REQUEST", message="Current password and new password are required."), 400

    if confirm_password is not None and new_password != confirm_password:
        return jsonify(error="PASSWORDS_DO_NOT_MATCH", message="New password and confirmation password do not match."), 400

    ip_addr = request.headers.get("X-Forwarded-For", request.remote_addr or "127.0.0.1")
    if "," in ip_addr:
        ip_addr = ip_addr.split(",")[0].strip()

    try:
        result = AuthService.change_password(g.current_user_id, current_password, new_password, ip_addr)
        return jsonify(result), 200
    except ValueError as val_err:
        return jsonify(error="PASSWORD_POLICY_VIOLATION", message=str(val_err)), 400
    except PermissionError as perm_err:
        return jsonify(error="AUTHENTICATION_FAILED", message=str(perm_err)), 403


@blueprint.get("/auth/me")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
def me():
    """Returns profile of currently authenticated user."""
    user = g.current_user
    return jsonify({
        "user": user.to_dict(mask_pii=False),
        "role": g.current_role,
        "scopes": [s.to_dict() for s in g.user_scopes],
        "mfa_enabled": user.mfa_enabled,
        "session_id": g.current_session_id,
        "navigation": PERMITTED_NAVIGATION.get(g.current_role, []),
    }), 200


@blueprint.post("/auth/mfa/setup")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
def setup_mfa():
    """Generates new Base32 TOTP secret and provisioning URI."""
    info = AuthService.setup_mfa(g.current_user)
    return jsonify(info), 200


@blueprint.post("/auth/mfa/confirm")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
def confirm_mfa():
    """Confirms and activates TOTP for user."""
    data = request.get_json(silent=True) or {}
    totp_code = data.get("totp_code")
    secret = data.get("secret")
    if not totp_code:
        return jsonify(error="INVALID_REQUEST", message="TOTP code is required."), 400

    success = AuthService.confirm_mfa(g.current_user, totp_code, secret)
    if not success:
        return jsonify(error="INVALID_CODE", message="Invalid TOTP code. Please try again."), 400

    return jsonify(status="MFA_ENABLED", message="Two-factor authentication successfully activated."), 200


@blueprint.post("/auth/mfa/disable")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
def disable_mfa():
    """Disables optional MFA for student/lecturer. Prohibited (403) for mandatory roles."""
    if g.current_role in ("ACADEMIC_OFFICE", "ID_ADMIN"):
        return jsonify(error="MFA_MANDATORY_ROLE", message="MFA is strictly mandatory for administrative and academic office roles."), 403
    g.current_user.mfa_enabled = False
    g.current_user.mfa_secret_enc = None
    record_audit("MFA_DISABLED", "USER", g.current_user.institutional_id, actor_user_id=g.current_user_id)
    db.session.commit()
    return jsonify(status="MFA_DISABLED", message="Two-factor authentication disabled."), 200


# ─────────────────────────────────────────────────────────────────────────────
# B. ID Admin — Tab 1: User Directory & Bulk Onboarding
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.get("/users")
@require_auth(roles=["ID_ADMIN"])
def list_users():
    role = request.args.get("role")
    is_active = request.args.get("is_active")
    q = request.args.get("q")
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 250))

    result = UserManagementService.list_users(role, is_active, q, page, per_page)
    result["users"] = result["items"]
    return jsonify(result), 200


@blueprint.post("/users")
@require_auth(roles=["ID_ADMIN"])
def create_user():
    data = request.get_json(silent=True) or {}
    try:
        user = UserManagementService.create_user(data, g.current_user_id)
        return jsonify(user=user.to_dict(mask_pii=True)), 201
    except ValueError as exc:
        return jsonify(error="INVALID_USER_DATA", message=str(exc)), 400


@blueprint.post("/users/bulk-onboard")
@require_auth(roles=["ID_ADMIN"])
def bulk_onboard():
    if "file" not in request.files:
        return jsonify(error="MISSING_FILE", message="CSV file is required."), 400

    file = request.files["file"]
    if not file.filename.endswith(".csv"):
        return jsonify(error="INVALID_FILE_TYPE", message="Only .csv files are supported."), 400

    try:
        content = file.read()
        summary = UserManagementService.bulk_onboard_students(content, g.current_user_id)
        return jsonify(summary), 200
    except Exception as exc:
        logger.error("[users/bulk-onboard] Error: %s", exc)
        return jsonify(error="BULK_ONBOARD_FAILED", message=str(exc)), 400


@blueprint.patch("/users/<int:user_id>/status")
@require_auth(roles=["ID_ADMIN"])
def set_user_status(user_id: int):
    data = request.get_json(silent=True) or {}
    is_active = data.get("is_active")
    reason = data.get("reason")

    if is_active is None or not reason:
        return jsonify(error="INVALID_REQUEST", message="'is_active' and non-empty 'reason' are required."), 400

    try:
        UserManagementService.set_user_status(user_id, bool(is_active), reason, g.current_user_id)
        return jsonify(status="SUCCESS", message=f"User status updated to {'ACTIVE' if is_active else 'SUSPENDED'}."), 200
    except ValueError as exc:
        return jsonify(error="INVALID_USER", message=str(exc)), 400


@blueprint.post("/users/<int:user_id>/reset-password")
@require_auth(roles=["ID_ADMIN"])
def reset_password(user_id: int):
    data = request.get_json(silent=True) or {}
    new_password = data.get("new_password")
    reason = data.get("reason", "Administrative password reset")

    if not new_password:
        return jsonify(error="INVALID_REQUEST", message="New password is required."), 400

    try:
        UserManagementService.reset_password(user_id, new_password, reason, g.current_user_id)
        return jsonify(status="SUCCESS", message="Password reset successfully. Active sessions revoked."), 200
    except ValueError as exc:
        return jsonify(error="PASSWORD_POLICY_VIOLATION", message=str(exc)), 400


# ─────────────────────────────────────────────────────────────────────────────
# C. ID Admin — Tab 2: Role & Access Matrix
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.patch("/users/<int:user_id>/role")
@require_auth(roles=["ID_ADMIN"])
def change_user_role(user_id: int):
    data = request.get_json(silent=True) or {}
    role_name = data.get("role_name")
    reason = data.get("reason")

    if not role_name or not reason:
        return jsonify(error="INVALID_REQUEST", message="'role_name' and non-empty 'reason' are mandatory."), 400

    try:
        RoleAccessService.change_user_role(user_id, role_name, reason, g.current_user_id)
        return jsonify(status="SUCCESS", message=f"User role updated to {role_name.upper()}."), 200
    except ValueError as exc:
        return jsonify(error="INVALID_ROLE_OPERATION", message=str(exc)), 400


@blueprint.get("/scopes")
@require_auth(roles=["ID_ADMIN", "ACADEMIC_OFFICE", "ADMIN"])
def list_all_scopes():
    scopes = RoleAccessService.list_all_scopes()
    return jsonify(scopes=scopes), 200


@blueprint.get("/users/<int:user_id>/scopes")
@require_auth(roles=["ID_ADMIN"])
def get_user_scopes(user_id: int):
    scopes = RoleAccessService.list_user_scopes(user_id)
    return jsonify(scopes=scopes), 200


@blueprint.post("/users/<int:user_id>/scopes")
@require_auth(roles=["ID_ADMIN"])
def grant_user_scope(user_id: int):
    data = request.get_json(silent=True) or {}
    scope_type = data.get("scope_type")
    scope_value = data.get("scope_value") or (str(data.get("target_entity_id")) if data.get("target_entity_id") is not None and str(data.get("target_entity_id")).strip() != "" else "ALL")
    reason = data.get("reason")

    if not scope_type or not scope_value or not reason:
        return jsonify(error="INVALID_REQUEST", message="'scope_type', 'scope_value', and 'reason' are mandatory."), 400

    expires_at = None
    if data.get("expires_at"):
        try:
            expires_at = datetime.fromisoformat(data["expires_at"])
        except Exception:
            return jsonify(error="INVALID_DATE", message="expires_at must be an ISO format timestamp."), 400

    try:
        scope = RoleAccessService.grant_scope(user_id, scope_type, scope_value, reason, g.current_user_id, expires_at)
        return jsonify(scope=scope.to_dict()), 201
    except ValueError as exc:
        return jsonify(error="INVALID_SCOPE", message=str(exc)), 400


@blueprint.delete("/users/<int:user_id>/scopes/<int:scope_id>")
@require_auth(roles=["ID_ADMIN"])
def revoke_user_scope(user_id: int, scope_id: int):
    reason = request.args.get("reason", "Scope revoked by ID Admin")
    try:
        RoleAccessService.revoke_scope(scope_id, g.current_user_id, reason)
        return jsonify(status="SUCCESS", message="Scope revoked."), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404


# ─────────────────────────────────────────────────────────────────────────────
# D. ID Admin — Tab 3: Session & Audit Logs
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.get("/sessions")
@require_auth(roles=["ID_ADMIN"])
def list_sessions():
    sessions = SessionAuditService.list_active_sessions()
    return jsonify(sessions=sessions), 200


@blueprint.delete("/sessions/<session_id>")
@require_auth(roles=["ID_ADMIN"])
def force_revoke_session(session_id: str):
    reason = request.args.get("reason", "Force revoked by Administrator")
    try:
        SessionAuditService.force_revoke_session(session_id, g.current_user_id, reason)
        return jsonify(status="SUCCESS", message=f"Session {session_id} has been forcefully revoked."), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404


@blueprint.get("/audit-logs")
@require_auth(roles=["ID_ADMIN"])
def get_audit_logs():
    actor_id = request.args.get("actor_user_id", type=int)
    action_type = request.args.get("action_type")
    target_entity = request.args.get("target_entity")
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 25))

    date_from = None
    if request.args.get("date_from"):
        try:
            date_from = datetime.fromisoformat(request.args["date_from"])
        except Exception:
            pass

    date_to = None
    if request.args.get("date_to"):
        try:
            date_to = datetime.fromisoformat(request.args["date_to"])
        except Exception:
            pass

    res = SessionAuditService.query_audit_logs(actor_id, action_type, target_entity, date_from, date_to, page, per_page)
    return jsonify(res), 200


@blueprint.get("/audit-logs/export")
@require_auth(roles=["ID_ADMIN"])
def export_audit_logs():
    actor_id = request.args.get("actor_user_id", type=int)
    action_type = request.args.get("action_type")
    target_entity = request.args.get("target_entity")

    csv_data = SessionAuditService.export_audit_csv(actor_id, action_type, target_entity)
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=mais_audit_trail.csv"}
    )


@blueprint.get("/audit-logs/verify")
@require_auth(roles=["ID_ADMIN"])
def verify_audit():
    report = verify_audit_chain()
    if isinstance(report, dict) and "status" not in report:
        report["status"] = "VALID" if report.get("valid") else "TAMPERED"
    return jsonify(report), 200


# ─────────────────────────────────────────────────────────────────────────────
# E. ID Admin — Tab 4: System Health, SQLite WAL Backup & Settings
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.get("/system/health")
@require_auth(roles=["ID_ADMIN"])
def system_health_admin():
    details = SystemHealthService.get_health_details()
    return jsonify(details), 200


@blueprint.post("/system/modules/<module_name>/maintenance")
@require_auth(roles=["ID_ADMIN"])
def toggle_module_maintenance(module_name: str):
    data = request.get_json(silent=True) or {}
    enabled = bool(data.get("enabled", True))
    try:
        SystemHealthService.set_module_maintenance(module_name, enabled, g.current_user_id)
        return jsonify(
            status="SUCCESS",
            module=module_name,
            state="MAINTENANCE" if enabled else "ONLINE"
        ), 200
    except ValueError as exc:
        return jsonify(error="INVALID_OPERATION", message=str(exc)), 400


@blueprint.post("/system/backup")
@require_auth(roles=["ID_ADMIN"])
def run_database_backup():
    try:
        result = SystemHealthService.create_database_backup(g.current_user_id)
        return jsonify(result), 200
    except Exception as exc:
        logger.error("[system/backup] Backup error: %s", exc)
        return jsonify(error="BACKUP_FAILED", message=str(exc)), 500


@blueprint.get("/system/settings")
@require_auth(roles=["ID_ADMIN"])
def get_system_settings():
    settings = SystemHealthService.list_settings()
    return jsonify(settings=settings), 200


@blueprint.put("/system/settings/<key>")
@require_auth(roles=["ID_ADMIN"])
def update_system_setting(key: str):
    data = request.get_json(silent=True) or {}
    value = data.get("value")
    is_secret = bool(data.get("is_secret", False))

    if value is None:
        return jsonify(error="INVALID_REQUEST", message="Value is required."), 400

    try:
        updated = SystemHealthService.update_setting(key, value, is_secret, g.current_user_id)
        return jsonify(setting=updated), 200
    except Exception as exc:
        return jsonify(error="UPDATE_FAILED", message=str(exc)), 500

@blueprint.get("/system/ai-mode")
@require_auth(roles=["ID_ADMIN"])
def get_ai_mode():
    return jsonify(mode=SystemHealthService.get_ai_bot_mode()), 200


@blueprint.put("/system/ai-mode")
@require_auth(roles=["ID_ADMIN"])
def update_ai_mode():
    data = request.get_json(silent=True) or {}
    mode_val = data.get("mode")
    if not isinstance(mode_val, str) or mode_val.upper().strip() not in ("FULL", "LIGHTWEIGHT"):
        return jsonify(
            error="INVALID_REQUEST",
            message="Field 'mode' must be either 'FULL' or 'LIGHTWEIGHT'.",
        ), 400

    try:
        new_mode = SystemHealthService.set_ai_bot_mode(mode_val, g.current_user_id)
        return jsonify(mode=new_mode, message="AI working mode updated"), 200
    except ValueError as exc:
        return jsonify(error="INVALID_REQUEST", message=str(exc)), 400
    except Exception as exc:
        logger.error("[system/ai-mode] Update failed: %s", exc)
        return jsonify(error="UPDATE_FAILED", message=str(exc)), 500


from modules.iam.routes_extended import register_extended_iam_routes
from modules.iam.routes_profile import register_profile_routes
register_extended_iam_routes(blueprint)
register_profile_routes(blueprint)
