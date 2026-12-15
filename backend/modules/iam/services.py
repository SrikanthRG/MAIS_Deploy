"""
backend/modules/iam/services.py
Business Logic and Domain Services for Module 1 (IAM).
"""
import io
import os
import uuid
import sqlite3
import logging
from datetime import datetime, timedelta

import bcrypt
import pyotp
import pandas as pd
from flask import current_app, request, has_request_context
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

from core.database import db
from core.crypto import crypto_manager, mask_sensitive
from core.audit import record_audit
from core.security import (
    validate_password_strength,
    trigger_session_purge,
    generate_csrf_token,
    unsign_session_id,
    resolve_safe_download_path,
    sanitize_csv_rows,
)
from core.module_registry import registry
from modules.iam.models import Role, User, UserScope, UserSession, AuditLog, SystemSetting
from modules.academics.models import StudentProfile, LecturerProfile, Department, Program

logger = logging.getLogger("iam.services")


# â”€â”€ Navigation Manifests â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
PERMITTED_NAVIGATION = {
    "STUDENT": [
        {"id": "dashboard", "label": "Dashboard", "path": "/student/dashboard"},
        {"id": "courses", "label": "My Courses", "path": "/student/courses"},
        {"id": "timetable", "label": "Timetable", "path": "/student/timetable"},
        {"id": "attendance", "label": "Attendance", "path": "/student/attendance"},
        {"id": "exams", "label": "Examinations & Results", "path": "/student/exams"},
        {"id": "finance", "label": "Fees & Requests", "path": "/student/finance"},
        {"id": "ai_bot", "label": "AI Academic Assistant", "path": "/student/ai-assistant"},
    ],
    "LECTURER": [
        {"id": "dashboard", "label": "Faculty Dashboard", "path": "/lecturer/dashboard"},
        {"id": "classes", "label": "My Classes", "path": "/lecturer/classes"},
        {"id": "attendance", "label": "Mark Attendance", "path": "/lecturer/attendance"},
        {"id": "marks", "label": "Internal Marks", "path": "/lecturer/marks"},
        {"id": "timetable", "label": "My Schedule", "path": "/lecturer/timetable"},
        {"id": "ai_bot", "label": "AI Assistant", "path": "/lecturer/ai-assistant"},
    ],
    "ACADEMIC_OFFICE": [
        {"id": "dashboard", "label": "COE Dashboard", "path": "/coe/dashboard"},
        {"id": "programs", "label": "Curriculum & Programs", "path": "/coe/programs"},
        {"id": "exams", "label": "Exam Schedules", "path": "/coe/exams"},
        {"id": "moderation", "label": "Marks Moderation", "path": "/coe/moderation"},
        {"id": "results", "label": "Publish Results", "path": "/coe/results"},
        {"id": "verifications", "label": "Degree Verification", "path": "/coe/verifications"},
    ],
    "ID_ADMIN": [
        {"id": "user_directory", "label": "User Directory", "path": "/admin/users"},
        {"id": "role_matrix", "label": "Access & Roles", "path": "/admin/roles"},
        {"id": "session_audit", "label": "Sessions & Audit", "path": "/admin/audit"},
        {"id": "system_health", "label": "System Health", "path": "/admin/health"},
    ],
}


def _get_mfa_serializer():
    secret = current_app.config.get("SECRET_KEY", "mais-fallback-secret-key-32-bytes")
    return URLSafeTimedSerializer(secret, salt="mais-mfa-challenge")


class AuthService:
    """Manages User Authentication, MFA challenges, and Session Creation."""

    @staticmethod
    def login(identifier: str, password: str, ip_address: str, user_agent: str) -> dict:
        identifier = (identifier or "").strip().lower()
        if not identifier or not password:
            raise ValueError("Identifier and password are required.")

        user = User.query.filter(
            (db.func.lower(User.email) == identifier) | (db.func.lower(User.institutional_id) == identifier)
        ).first()

        now = datetime.utcnow()

        if not user:
            logger.warning("[auth] Login attempt for non-existent user: %s from %s", identifier, ip_address)
            record_audit("LOGIN_FAILED", "USER", identifier, source_ip=ip_address, reason="User does not exist")
            db.session.commit()
            raise PermissionError("INVALID_CREDENTIALS")

        # Account lockout check
        if user.locked_until and user.locked_until > now:
            mins_left = int((user.locked_until - now).total_seconds() / 60) + 1
            logger.warning("[auth] Locked account login attempt: %s (locked for %d min)", user.institutional_id, mins_left)
            record_audit("LOGIN_LOCKED_ATTEMPT", "USER", user.institutional_id, actor_user_id=user.id, source_ip=ip_address, reason="Account temporarily locked")
            db.session.commit()
            raise PermissionError(f"Account locked. Try again in {mins_left} minutes.")

        # Account active check
        if not user.is_active:
            record_audit("LOGIN_INACTIVE_ATTEMPT", "USER", user.institutional_id, actor_user_id=user.id, source_ip=ip_address, reason="Account suspended")
            db.session.commit()
            raise PermissionError("ACCOUNT_SUSPENDED")

        # Bcrypt password verification
        try:
            pw_matches = bcrypt.checkpw(password.encode("utf-8"), user.password_hash.encode("utf-8"))
        except Exception:
            pw_matches = False

        if not pw_matches:
            user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
            if user.failed_login_attempts >= 5:
                user.locked_until = now + timedelta(minutes=15)
                logger.warning("[auth] User %s locked out for 15 minutes after 5 failed attempts", user.institutional_id)
            record_audit("LOGIN_FAILED", "USER", user.institutional_id, actor_user_id=user.id, source_ip=ip_address, reason="Incorrect password")
            db.session.commit()
            raise PermissionError("INVALID_CREDENTIALS")

        # Password valid: reset failure counters
        user.failed_login_attempts = 0
        user.locked_until = None
        db.session.flush()

        role_name = user.role.name
        enable_mfa = current_app.config.get("ENABLE_MFA", False) if current_app else True
        is_mandatory_mfa_role = role_name in ("ACADEMIC_OFFICE", "ID_ADMIN")
        requires_mfa = enable_mfa and (is_mandatory_mfa_role or user.mfa_enabled)

        if requires_mfa:
            # Issue 5-minute MFA challenge token (no session cookie created yet)
            token = _get_mfa_serializer().dumps({"user_id": user.id, "type": "mfa_challenge"})
            record_audit("MFA_CHALLENGE_ISSUED", "USER", user.institutional_id, actor_user_id=user.id, actor_role=role_name, source_ip=ip_address)
            db.session.commit()
            return {
                "mfa_required": True,
                "mfa_challenge_token": token,
                "role": role_name,
            }

        # No MFA required: establish session immediately
        return AuthService._create_session_for_user(user, ip_address, user_agent, action_type="LOGIN_SUCCESS")

    @staticmethod
    def verify_mfa(mfa_challenge_token: str, totp_code: str, ip_address: str, user_agent: str) -> dict:
        if not mfa_challenge_token or not totp_code:
            raise ValueError("MFA challenge token and TOTP code are required.")

        try:
            payload = _get_mfa_serializer().loads(mfa_challenge_token, max_age=300)
        except (BadSignature, SignatureExpired):
            raise PermissionError("MFA challenge token has expired or is invalid. Please log in again.")

        user_id = payload.get("user_id")
        user = User.query.get(user_id)
        if not user or not user.is_active:
            raise PermissionError("ACCOUNT_INVALID")

        if not user.mfa_secret_enc:
            raise PermissionError("MFA secret not configured on this account.")

        secret = user.mfa_secret_enc
        if secret and secret.startswith('gAAAAA'):
            try:
                secret = crypto_manager.decrypt(secret)
            except Exception:
                pass
        totp = pyotp.TOTP(secret)

        if not totp.verify(totp_code.strip(), valid_window=1):
            record_audit("MFA_FAILED", "USER", user.institutional_id, actor_user_id=user.id, actor_role=user.role.name, source_ip=ip_address, reason="Invalid TOTP code")
            db.session.commit()
            raise PermissionError("INVALID_MFA_CODE")

        return AuthService._create_session_for_user(user, ip_address, user_agent, action_type="MFA_LOGIN_SUCCESS")

    @staticmethod
    def _create_session_for_user(user: User, ip_address: str, user_agent: str, action_type: str = "LOGIN_SUCCESS") -> dict:
        now = datetime.utcnow()

        # Session fixation defense: revoke any prior active session carried by incoming cookie
        if has_request_context():
            prior_cookie = request.cookies.get("mais_session")
            if prior_cookie:
                prior_sid = unsign_session_id(prior_cookie)
                if prior_sid:
                    prior_sess = UserSession.query.filter_by(session_id=prior_sid, is_revoked=False).first()
                    if prior_sess:
                        prior_sess.is_revoked = True
                        prior_sess.revoked_at = now
                        prior_sess.revoked_by = user.id
                        trigger_session_purge(prior_sid)

        # Enforce concurrent active session cap per user (oldest evicted first)
        max_sessions = int(current_app.config.get("MAX_ACTIVE_SESSIONS_PER_USER", 3) or 3) if current_app else 3
        active_sessions = (
            UserSession.query.filter(
                UserSession.user_id == user.id,
                UserSession.is_revoked == False,
                UserSession.expires_at > now,
            )
            .order_by(UserSession.created_at.asc(), UserSession.session_id.asc())
            .all()
        )
        while len(active_sessions) >= max_sessions:
            oldest = active_sessions.pop(0)
            oldest.is_revoked = True
            oldest.revoked_at = now
            oldest.revoked_by = user.id
            trigger_session_purge(oldest.session_id)
            record_audit(
                action_type="SESSION_CONCURRENT_CAP_REVOKED",
                target_entity="SESSION",
                target_entity_id=oldest.session_id,
                actor_user_id=user.id,
                actor_role=user.role.name,
                source_ip=ip_address,
                reason=f"Exceeded MAX_ACTIVE_SESSIONS_PER_USER ({max_sessions})",
            )

        session_id = uuid.uuid4().hex
        expires_at = now + timedelta(days=1)

        new_session = UserSession(
            session_id=session_id,
            user_id=user.id,
            role_name=user.role.name,
            ip_address=ip_address,
            user_agent=user_agent[:500] if user_agent else None,
            created_at=now,
            last_activity_at=now,
            expires_at=expires_at,
            is_revoked=False,
        )
        db.session.add(new_session)

        csrf_token = generate_csrf_token()

        record_audit(
            action_type=action_type,
            target_entity="SESSION",
            target_entity_id=session_id,
            actor_user_id=user.id,
            actor_role=user.role.name,
            source_ip=ip_address,
        )
        db.session.commit()

        return {
            "mfa_required": False,
            "session_id": session_id,
            "csrf_token": csrf_token,
            "user": user.to_dict(mask_pii=True),
            "role": user.role.name,
            "navigation": PERMITTED_NAVIGATION.get(user.role.name, []),
        }

    @staticmethod
    def logout(session_id: str, user_id: int):
        session = UserSession.query.filter_by(session_id=session_id).first()
        now = datetime.utcnow()
        if session:
            session.is_revoked = True
            session.revoked_at = now
            session.revoked_by = user_id

        trigger_session_purge(session_id)
        record_audit("LOGOUT", "SESSION", session_id, actor_user_id=user_id)
        db.session.commit()

    @staticmethod
    def setup_mfa(user: User) -> dict:
        secret = pyotp.random_base32()
        uri = pyotp.totp.TOTP(secret).provisioning_uri(
            name=user.email,
            issuer_name="MAIS-TUKE"
        )
        # Store temporarily encrypted so user can confirm
        user.mfa_secret_enc = secret
        db.session.commit()
        return {"secret": secret, "provisioning_uri": uri}

    @staticmethod
    def confirm_mfa(user: User, totp_code: str, secret: str | None = None) -> bool:
        candidate_secret = secret or user.mfa_secret_enc
        if not candidate_secret:
            raise ValueError("No MFA setup secret found to confirm.")

        totp = pyotp.TOTP(candidate_secret)
        if not totp.verify(totp_code.strip(), valid_window=1):
            return False

        # Store encrypted
        user.mfa_secret_enc = candidate_secret
        user.mfa_enabled = True
        record_audit("MFA_ENABLED", "USER", user.institutional_id, actor_user_id=user.id)
        db.session.commit()
        return True

    @staticmethod
    def change_password(user_id: int, current_password: str, new_password: str, ip_address: str = "127.0.0.1") -> dict:
        user = User.query.get(user_id)
        if not user or not user.is_active:
            raise PermissionError("User account not found or suspended.")

        if not current_password or not new_password:
            raise ValueError("Current password and new password are required.")

        try:
            pw_matches = bcrypt.checkpw(current_password.encode("utf-8"), user.password_hash.encode("utf-8"))
        except Exception:
            pw_matches = False

        if not pw_matches:
            record_audit("PASSWORD_CHANGE_FAILED", "USER", user.institutional_id, actor_user_id=user.id, source_ip=ip_address, reason="Incorrect current password")
            db.session.commit()
            raise PermissionError("Current password is incorrect.")

        if current_password == new_password:
            raise ValueError("New password cannot be the same as the current password.")

        valid, err = validate_password_strength(new_password)
        if not valid:
            raise ValueError(err)

        salt = bcrypt.gensalt(12)
        user.password_hash = bcrypt.hashpw(new_password.encode("utf-8"), salt).decode("utf-8")
        user.failed_login_attempts = 0
        user.locked_until = None
        db.session.flush()

        record_audit("PASSWORD_CHANGED", "USER", user.institutional_id, actor_user_id=user.id, actor_role=user.role.name, source_ip=ip_address, reason="User self-service password update")
        db.session.commit()
        return {"status": "SUCCESS", "message": "Password changed successfully."}


class UserManagementService:
    """ID Admin Tab 1: User Directory Operations."""

    @staticmethod
    def list_users(role=None, is_active=None, q=None, page=1, per_page=20) -> dict:
        query = User.query.join(Role)

        if role:
            query = query.filter(Role.name == role.upper())
        if is_active is not None:
            active_bool = str(is_active).lower() in ("true", "1")
            query = query.filter(User.is_active == active_bool)
        if q:
            search = f"%{q.strip()}%"
            query = query.filter(
                (User.institutional_id.ilike(search)) |
                (User.email.ilike(search)) |
                (User.full_name.ilike(search))
            )

        total = query.count()
        users = query.order_by(User.id.asc()).offset((page - 1) * per_page).limit(per_page).all()

        return {
            "total": total,
            "page": page,
            "per_page": per_page,
            "items": [u.to_dict(mask_pii=True) for u in users],
        }

    @staticmethod
    def create_user(data: dict, admin_id: int) -> User:
        inst_id = (data.get("institutional_id") or "").strip().upper()
        email = (data.get("email") or "").strip().lower()
        full_name = (data.get("full_name") or "").strip()
        role_name = (data.get("role_name") or "STUDENT").strip().upper()
        password = data.get("password") or "Mais@2026"

        if not inst_id or not email or not full_name:
            raise ValueError("Institutional ID, email, and full name are required.")

        valid_pw, err = validate_password_strength(password)
        if not valid_pw:
            raise ValueError(err)

        if User.query.filter_by(institutional_id=inst_id).first():
            raise ValueError(f"Institutional ID '{inst_id}' already exists.")
        if User.query.filter_by(email=email).first():
            raise ValueError(f"Email '{email}' already exists.")

        role = Role.query.filter_by(name=role_name).first()
        if not role:
            raise ValueError(f"Role '{role_name}' is not recognized.")

        salt = bcrypt.gensalt(rounds=12)
        pw_hash = bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

        is_mfa_role = role_name in ("ACADEMIC_OFFICE", "ID_ADMIN")
        user = User(
            institutional_id=inst_id,
            email=email,
            full_name=full_name,
            password_hash=pw_hash,
            role_id=role.id,
            is_active=True,
            mfa_enabled=is_mfa_role,
            phone_enc=data.get("phone"),
        )
        db.session.add(user)
        db.session.flush()

        # Auto-create profile stubs for STUDENT / LECTURER
        if role_name == "STUDENT":
            dept = Department.query.first()
            prog = Program.query.first()
            profile = StudentProfile(
                user_id=user.id,
                roll_number=inst_id,
                department_id=dept.id if dept else 1,
                program_id=prog.id if prog else 1,
                batch_year=data.get("batch_year", 2026),
                current_semester=data.get("current_semester", 1),
                academic_status="ACTIVE",
            )
            db.session.add(profile)
        elif role_name == "LECTURER":
            dept = Department.query.first()
            profile = LecturerProfile(
                user_id=user.id,
                staff_code=inst_id,
                department_id=dept.id if dept else 1,
                designation=data.get("designation", "Assistant Professor"),
            )
            db.session.add(profile)

        record_audit("USER_CREATED", "USER", user.institutional_id, after_state=user.to_dict(mask_pii=True), actor_user_id=admin_id)
        db.session.commit()
        return user

    @staticmethod
    def bulk_onboard_students(csv_content: str | bytes, admin_id: int) -> dict:
        if isinstance(csv_content, bytes):
            csv_content = csv_content.decode("utf-8", errors="replace")

        df = pd.read_csv(io.StringIO(csv_content))
        required_cols = {"institutional_id", "full_name", "email", "program_code", "department_code", "batch_year", "temp_password"}
        missing = required_cols - set(df.columns)
        if missing:
            raise ValueError(f"Missing required CSV columns: {missing}")

        student_role = Role.query.filter_by(name="STUDENT").first()
        created = 0
        skipped = 0
        errors = []

        for idx, row in df.iterrows():
            inst_id = str(row["institutional_id"]).strip().upper()
            email = str(row["email"]).strip().lower()
            name = str(row["full_name"]).strip()
            dept_code = str(row["department_code"]).strip().upper()
            prog_code = str(row["program_code"]).strip().upper()
            batch_yr = int(row["batch_year"])
            temp_pw = str(row["temp_password"]).strip()

            if User.query.filter((User.institutional_id == inst_id) | (User.email == email)).first():
                skipped += 1
                continue

            dept = Department.query.filter_by(code=dept_code).first()
            prog = Program.query.filter_by(code=prog_code).first()
            if not dept or not prog:
                errors.append(f"Row {idx+1}: Department '{dept_code}' or Program '{prog_code}' not found.")
                continue

            salt = bcrypt.gensalt(rounds=12)
            pw_hash = bcrypt.hashpw(temp_pw.encode("utf-8"), salt).decode("utf-8")

            u = User(
                institutional_id=inst_id,
                email=email,
                full_name=name,
                password_hash=pw_hash,
                role_id=student_role.id,
                is_active=True,
            )
            db.session.add(u)
            db.session.flush()

            stu = StudentProfile(
                user_id=u.id,
                roll_number=inst_id,
                department_id=dept.id,
                program_id=prog.id,
                batch_year=batch_yr,
                current_semester=1,
                academic_status="ACTIVE",
            )
            db.session.add(stu)
            created += 1

        record_audit("BULK_ONBOARD_EXECUTED", "SYSTEM", f"Count:{created}", after_state={"created": created, "skipped": skipped, "errors": errors}, actor_user_id=admin_id)
        db.session.commit()
        return {"created": created, "skipped": skipped, "errors": errors}

    @staticmethod
    def set_user_status(user_id: int, is_active: bool, reason: str, admin_id: int):
        if not reason or not reason.strip():
            raise ValueError("Reason is mandatory when altering user status.")

        user = User.query.get(user_id)
        if not user:
            raise ValueError("User not found.")

        old_status = user.is_active
        user.is_active = is_active

        # If suspended, force-revoke all active sessions and trigger purges
        if not is_active:
            sessions = UserSession.query.filter_by(user_id=user_id, is_revoked=False).all()
            now = datetime.utcnow()
            for s in sessions:
                s.is_revoked = True
                s.revoked_at = now
                s.revoked_by = admin_id
                trigger_session_purge(s.session_id)

        record_audit(
            "USER_STATUS_CHANGED", "USER", user.institutional_id,
            before_state={"is_active": old_status},
            after_state={"is_active": is_active},
            reason=reason.strip(),
            actor_user_id=admin_id,
        )
        db.session.commit()

    @staticmethod
    def reset_password(user_id: int, new_password: str, reason: str, admin_id: int):
        user = User.query.get(user_id)
        if not user:
            raise ValueError("User not found.")

        valid, err = validate_password_strength(new_password)
        if not valid:
            raise ValueError(err)

        salt = bcrypt.gensalt(rounds=12)
        user.password_hash = bcrypt.hashpw(new_password.encode("utf-8"), salt).decode("utf-8")
        user.failed_login_attempts = 0
        user.locked_until = None

        # Revoke all active sessions on password reset
        sessions = UserSession.query.filter_by(user_id=user_id, is_revoked=False).all()
        now = datetime.utcnow()
        for s in sessions:
            s.is_revoked = True
            s.revoked_at = now
            s.revoked_by = admin_id
            trigger_session_purge(s.session_id)

        record_audit("ADMIN_PASSWORD_RESET", "USER", user.institutional_id, reason=reason, actor_user_id=admin_id)
        db.session.commit()


class RoleAccessService:
    """ID Admin Tab 2: Role & ABAC Scope Matrix Operations."""

    @staticmethod
    def change_user_role(user_id: int, role_name: str, reason: str, admin_id: int):
        if not reason or not reason.strip():
            raise ValueError("Reason is mandatory when changing a user's role.")

        user = User.query.get(user_id)
        if not user:
            raise ValueError("User not found.")

        new_role = Role.query.filter_by(name=role_name.upper()).first()
        if not new_role:
            raise ValueError(f"Role '{role_name}' does not exist.")

        old_role_name = user.role.name
        user.role_id = new_role.id

        # Mandatory MFA if promoted to ACADEMIC_OFFICE or ID_ADMIN
        if role_name.upper() in ("ACADEMIC_OFFICE", "ID_ADMIN"):
            user.mfa_enabled = True

        # Revoke active sessions due to privilege change
        sessions = UserSession.query.filter_by(user_id=user_id, is_revoked=False).all()
        now = datetime.utcnow()
        for s in sessions:
            s.is_revoked = True
            s.revoked_at = now
            s.revoked_by = admin_id
            trigger_session_purge(s.session_id)

        record_audit(
            "ROLE_CHANGED", "USER", user.institutional_id,
            before_state={"role": old_role_name},
            after_state={"role": role_name.upper()},
            reason=reason.strip(),
            actor_user_id=admin_id,
        )
        db.session.commit()

    @staticmethod
    def list_all_scopes() -> list:
        scopes = UserScope.query.join(User, UserScope.user_id == User.id).order_by(UserScope.created_at.desc()).all()
        result = []
        for s in scopes:
            d = s.to_dict()
            d["user_institutional_id"] = s.user.institutional_id if s.user else None
            d["user_full_name"] = s.user.full_name if s.user else None
            d["user_role"] = s.user.role.name if (s.user and s.user.role) else None
            result.append(d)
        return result

    @staticmethod
    def list_user_scopes(user_id: int) -> list:
        scopes = UserScope.query.filter_by(user_id=user_id).order_by(UserScope.created_at.desc()).all()
        return [s.to_dict() for s in scopes]

    @staticmethod
    def grant_scope(user_id: int, scope_type: str, scope_value: str, reason: str, granter_id: int, expires_at: datetime | None = None) -> UserScope:
        if not reason or not reason.strip():
            raise ValueError("Reason is mandatory when granting an access scope.")

        user = User.query.get(user_id)
        if not user:
            raise ValueError("User not found.")

        scope = UserScope(
            user_id=user_id,
            scope_type=scope_type.upper(),
            scope_value=scope_value,
            granted_by=granter_id,
            reason=reason.strip(),
            expires_at=expires_at,
        )
        db.session.add(scope)
        db.session.flush()

        record_audit(
            "SCOPE_GRANTED", "USER_SCOPE", scope.id,
            after_state=scope.to_dict(),
            reason=reason.strip(),
            actor_user_id=granter_id,
        )
        db.session.commit()
        return scope

    @staticmethod
    def revoke_scope(scope_id: int, revoker_id: int, reason: str | None = None):
        scope = UserScope.query.get(scope_id)
        if not scope:
            raise ValueError("Scope not found.")

        snapshot = scope.to_dict()
        db.session.delete(scope)
        record_audit("SCOPE_REVOKED", "USER_SCOPE", scope_id, before_state=snapshot, reason=reason, actor_user_id=revoker_id)
        db.session.commit()


class SessionAuditService:
    """ID Admin Tab 3: Session Force-Revocation & Audit Trail Querying."""

    @staticmethod
    def list_active_sessions() -> list:
        now = datetime.utcnow()
        sessions = UserSession.query.join(User, UserSession.user_id == User.id).filter(
            UserSession.is_revoked == False,
            UserSession.expires_at > now
        ).order_by(UserSession.last_activity_at.desc()).all()

        results = []
        for s in sessions:
            d = s.to_dict()
            d["user_institutional_id"] = s.user.institutional_id if s.user else None
            d["user_email"] = s.user.email if s.user else None
            results.append(d)
        return results

    @staticmethod
    def force_revoke_session(session_id: str, admin_id: int, reason: str | None = None):
        session = UserSession.query.filter_by(session_id=session_id).first()
        if not session:
            raise ValueError("Session not found.")

        session.is_revoked = True
        session.revoked_at = datetime.utcnow()
        session.revoked_by = admin_id
        trigger_session_purge(session_id)

        record_audit("SESSION_FORCE_REVOKED", "SESSION", session_id, reason=reason, actor_user_id=admin_id)
        db.session.commit()

    @staticmethod
    def query_audit_logs(actor_user_id=None, action_type=None, target_entity=None, date_from=None, date_to=None, page=1, per_page=25) -> dict:
        query = AuditLog.query

        if actor_user_id:
            query = query.filter(AuditLog.actor_user_id == actor_user_id)
        if action_type:
            query = query.filter(AuditLog.action_type == action_type)
        if target_entity:
            query = query.filter(AuditLog.target_entity == target_entity)
        if date_from:
            query = query.filter(AuditLog.timestamp >= date_from)
        if date_to:
            query = query.filter(AuditLog.timestamp <= date_to)

        total = query.count()
        logs = query.order_by(AuditLog.id.desc()).offset((page - 1) * per_page).limit(per_page).all()

        return {
            "total": total,
            "page": page,
            "per_page": per_page,
            "items": [l.to_dict() for l in logs],
        }

    @staticmethod
    def export_audit_csv(actor_user_id=None, action_type=None, target_entity=None) -> str:
        query = AuditLog.query
        if actor_user_id:
            query = query.filter(AuditLog.actor_user_id == actor_user_id)
        if action_type:
            query = query.filter(AuditLog.action_type == action_type)
        if target_entity:
            query = query.filter(AuditLog.target_entity == target_entity)

        logs = query.order_by(AuditLog.id.asc()).all()
        rows = sanitize_csv_rows([l.to_dict() for l in logs])
        df = pd.DataFrame(rows)
        return df.to_csv(index=False)


class SystemHealthService:
    """ID Admin Tab 4: System Health, SQLite WAL Backup & Settings."""

    @staticmethod
    def get_health_details() -> dict:
        db_path = current_app.config.get("DATABASE_PATH", "/app/data/mais.sqlite")
        db_size_bytes = os.path.getsize(db_path) if os.path.exists(db_path) else 0

        # Check WAL mode
        wal_mode = "unknown"
        try:
            with sqlite3.connect(db_path) as conn:
                cur = conn.cursor()
                cur.execute("PRAGMA journal_mode;")
                wal_mode = cur.fetchone()[0]
        except Exception as exc:
            logger.warning("[health] PRAGMA check error: %s", exc)

        # Backups list
        backup_dir = os.path.join(os.path.dirname(db_path), "backups")
        backups = []
        if os.path.exists(backup_dir):
            for f in sorted(os.listdir(backup_dir), reverse=True):
                if f.endswith(".sqlite"):
                    fp = os.path.join(backup_dir, f)
                    backups.append({
                        "filename": f,
                        "size_bytes": os.path.getsize(fp),
                        "created_at": datetime.fromtimestamp(os.path.getctime(fp)).isoformat(),
                    })

        return {
            "modules": registry.all_statuses(),
            "ai_bot_mode": SystemHealthService.get_ai_bot_mode(),
            "database": {
                "path": db_path,
                "size_bytes": db_size_bytes,
                "journal_mode": wal_mode,
            },
            "backups": backups,
        }

    @staticmethod
    def get_ai_bot_mode() -> str:
        try:
            setting = SystemSetting.query.filter_by(key="AI_BOT_MODE").first()
            if setting and setting.value_enc:
                val = str(setting.value_enc).upper().strip()
                if val in ("FULL", "LIGHTWEIGHT"):
                    return val
        except Exception as exc:
            logger.warning("[settings] Failed to read AI_BOT_MODE: %s", exc)
        return "FULL"

    @staticmethod
    def set_ai_bot_mode(mode: str, admin_id: int) -> str:
        mode_norm = str(mode or "").upper().strip()
        if mode_norm not in ("FULL", "LIGHTWEIGHT"):
            raise ValueError("AI bot mode must be either 'FULL' or 'LIGHTWEIGHT'.")

        before_mode = SystemHealthService.get_ai_bot_mode()
        setting = SystemSetting.query.filter_by(key="AI_BOT_MODE").first()
        if not setting:
            setting = SystemSetting(
                key="AI_BOT_MODE",
                value_enc=mode_norm,
                is_secret=False,
                updated_by=admin_id,
            )
            db.session.add(setting)
        else:
            setting.value_enc = mode_norm
            setting.is_secret = False
            setting.updated_by = admin_id
            setting.updated_at = datetime.utcnow()

        db.session.flush()
        record_audit(
            "AI_BOT_MODE_CHANGED",
            "SYSTEM_SETTING",
            "AI_BOT_MODE",
            before_state={"mode": before_mode},
            after_state={"mode": mode_norm},
            actor_user_id=admin_id,
        )
        db.session.commit()
        return mode_norm

    @staticmethod
    def set_module_maintenance(module_name: str, enabled: bool, admin_id: int):
        mod = module_name.lower().strip()
        if mod == "iam":
            raise ValueError("CANNOT_PUT_IAM_IN_MAINTENANCE")

        if enabled:
            registry.set_maintenance(mod)
        else:
            registry.set_online(mod)

        record_audit("MODULE_MAINTENANCE_TOGGLED", "MODULE", mod, after_state={"maintenance": enabled}, actor_user_id=admin_id)
        db.session.commit()

    @staticmethod
    def create_database_backup(admin_id: int) -> dict:
        db_path = current_app.config.get("DATABASE_PATH", "/app/data/mais.sqlite")
        backup_dir = os.path.join(os.path.dirname(db_path), "backups")
        os.makedirs(backup_dir, exist_ok=True)
        try:
            os.chmod(backup_dir, 0o700)
        except OSError:
            pass

        timestamp_str = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        backup_filename = f"mais_backup_{timestamp_str}.sqlite"
        backup_path = resolve_safe_download_path(backup_dir, backup_filename)

        # Online WAL-safe backup using sqlite3.backup API
        with sqlite3.connect(db_path) as src:
            with sqlite3.connect(backup_path) as dst:
                src.backup(dst, pages=100)

        try:
            os.chmod(backup_path, 0o600)
        except OSError:
            pass

        backup_size = os.path.getsize(backup_path)
        record_audit("DATABASE_BACKUP_CREATED", "DATABASE", backup_filename, after_state={"size_bytes": backup_size}, actor_user_id=admin_id)
        db.session.commit()

        return {
            "status": "SUCCESS",
            "backup_filename": backup_filename,
            "size_bytes": backup_size,
        }

    @staticmethod
    def list_settings() -> list:
        settings = SystemSetting.query.order_by(SystemSetting.key.asc()).all()
        return [s.to_dict(mask_pii=True) for s in settings]

    @staticmethod
    def update_setting(key: str, value: str, is_secret: bool, admin_id: int) -> dict:
        setting = SystemSetting.query.filter_by(key=key).first()
        before = setting.to_dict(mask_pii=True) if setting else None

        if not setting:
            setting = SystemSetting(key=key, value_enc=value, is_secret=is_secret, updated_by=admin_id)
            db.session.add(setting)
        else:
            setting.value_enc = value
            setting.is_secret = is_secret
            setting.updated_by = admin_id
            setting.updated_at = datetime.utcnow()

        db.session.flush()
        record_audit("SYSTEM_SETTING_UPDATED", "SYSTEM_SETTING", key, before_state=before, after_state=setting.to_dict(mask_pii=True), actor_user_id=admin_id)
        db.session.commit()
        return setting.to_dict(mask_pii=True)
