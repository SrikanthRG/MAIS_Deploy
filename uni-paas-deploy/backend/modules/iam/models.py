"""
backend/modules/iam/models.py
SQLAlchemy 2.0 ORM models for Identity & Access Management (IAM).
All secondary civil/contact/demographic fields in UserProfile are Fernet-encrypted at rest.
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey, Text, CheckConstraint
)
from sqlalchemy.orm import relationship
from core.database import db
from core.crypto import EncryptedString, mask_sensitive


class Role(db.Model):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False)
    description = Column(String(255), nullable=True)

    users = relationship("User", back_populates="role", lazy="select")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
        }


class User(db.Model):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    institutional_id = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False, index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    mfa_enabled = Column(Boolean, nullable=False, default=False)
    mfa_secret_enc = Column(EncryptedString, nullable=True)
    phone_enc = Column(EncryptedString, nullable=True)
    failed_login_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    role = relationship("Role", back_populates="users", lazy="joined")
    scopes = relationship("UserScope", foreign_keys="UserScope.user_id", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("UserSession", foreign_keys="UserSession.user_id", back_populates="user", cascade="all, delete-orphan")
    profile = relationship("UserProfile", uselist=False, back_populates="user", cascade="all, delete-orphan")

    def to_dict(self, mask_pii: bool = True):
        inst_id = mask_sensitive(self.institutional_id) if mask_pii else self.institutional_id
        email_val = mask_sensitive(self.email) if mask_pii else self.email
        phone_val = mask_sensitive(self.phone_enc) if (mask_pii and self.phone_enc) else self.phone_enc

        return {
            "id": self.id,
            "institutional_id": inst_id,
            "email": email_val,
            "full_name": self.full_name,
            "role": self.role.name if self.role else None,
            "is_active": self.is_active,
            "mfa_enabled": self.mfa_enabled,
            "phone": phone_val,
            "failed_login_attempts": self.failed_login_attempts,
            "locked_until": self.locked_until.isoformat() if self.locked_until else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class UserScope(db.Model):
    __tablename__ = "user_scopes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    scope_type = Column(String(50), nullable=False)
    scope_value = Column(String(255), nullable=False)
    granted_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    reason = Column(Text, nullable=False)
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id], back_populates="scopes")
    granter = relationship("User", foreign_keys=[granted_by])

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "scope_type": self.scope_type,
            "scope_value": self.scope_value,
            "granted_by": self.granted_by,
            "reason": self.reason,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class UserSession(db.Model):
    __tablename__ = "user_sessions"

    session_id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role_name = Column(String(50), nullable=False)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_activity_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    is_revoked = Column(Boolean, nullable=False, default=False)
    revoked_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    revoked_at = Column(DateTime, nullable=True)

    user = relationship("User", foreign_keys=[user_id], back_populates="sessions")

    def to_dict(self):
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "role_name": self.role_name,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_activity_at": self.last_activity_at.isoformat() if self.last_activity_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "is_revoked": self.is_revoked,
        }


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow)
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    actor_role = Column(String(50), nullable=True)
    action_type = Column(String(100), nullable=False)
    target_entity = Column(String(100), nullable=False, index=True)
    target_entity_id = Column(String(100), nullable=True, index=True)
    source_ip = Column(String(45), nullable=True)
    before_state = Column(Text, nullable=True)
    after_state = Column(Text, nullable=True)
    reason = Column(Text, nullable=True)
    prev_hash = Column(String(64), nullable=True)
    entry_hash = Column(String(64), nullable=False)

    actor = relationship("User", foreign_keys=[actor_user_id])

    def to_dict(self):
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "actor_user_id": self.actor_user_id,
            "actor_role": self.actor_role,
            "action_type": self.action_type,
            "target_entity": self.target_entity,
            "target_entity_id": self.target_entity_id,
            "source_ip": self.source_ip,
            "before_state": self.before_state,
            "after_state": self.after_state,
            "reason": self.reason,
            "prev_hash": self.prev_hash,
            "entry_hash": self.entry_hash,
        }


class SystemSetting(db.Model):
    __tablename__ = "system_settings"

    key = Column(String(100), primary_key=True)
    value_enc = Column(EncryptedString, nullable=False)
    is_secret = Column(Boolean, nullable=False, default=False)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    updater = relationship("User", foreign_keys=[updated_by])

    def to_dict(self, mask_pii: bool = True):
        val = "***SECRET***" if (mask_pii and self.is_secret) else self.value_enc
        return {
            "key": self.key,
            "value": val,
            "is_secret": self.is_secret,
            "updated_by": self.updated_by,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ImpersonationSession(db.Model):
    __tablename__ = "impersonation_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    admin_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reason = Column(Text, nullable=False)
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    ended_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)

    admin_user = relationship("User", foreign_keys=[admin_user_id], lazy="joined")
    target_user = relationship("User", foreign_keys=[target_user_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "admin_user_id": self.admin_user_id,
            "admin_name": self.admin_user.full_name if self.admin_user else None,
            "target_user_id": self.target_user_id,
            "target_name": self.target_user.full_name if self.target_user else None,
            "target_role": self.target_user.role.name if (self.target_user and self.target_user.role) else None,
            "reason": self.reason,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "is_active": self.is_active,
        }


# =============================================================================
# COMPREHENSIVE ACADEMIC & DEMOGRAPHICS USER PROFILE (ALL PII FERNET-ENCRYPTED)
# =============================================================================

class UserProfile(db.Model):
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)

    # 1. Name & Secondary Institutional Card/Study Identifiers (Fernet Encrypted)
    chip_card_number = Column(EncryptedString, nullable=True)
    student_number = Column(EncryptedString, nullable=True)
    study_number = Column(EncryptedString, nullable=True)

    # 2. Demographics & Civil Identification (Fernet Encrypted)
    birth_date = Column(EncryptedString, nullable=True)
    place_of_birth = Column(EncryptedString, nullable=True)
    personal_id_number = Column(EncryptedString, nullable=True)
    id_card_number = Column(EncryptedString, nullable=True)
    passport_number = Column(EncryptedString, nullable=True)
    citizenship = Column(EncryptedString, nullable=True)
    marital_status = Column(EncryptedString, nullable=True)
    health_status = Column(EncryptedString, nullable=True)

    # 3. Addresses (Fernet Encrypted)
    permanent_address = Column(EncryptedString, nullable=True)
    correspondence_address = Column(EncryptedString, nullable=True)

    # 4. Contacts (Fernet Encrypted)
    phone = Column(EncryptedString, nullable=True)
    email = Column(EncryptedString, nullable=True)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id], back_populates="profile")

    def to_dict(self, mask_pii: bool = False):
        def _maybe_mask(val, tail=4):
            if not val:
                return val
            return mask_sensitive(val, visible_tail=tail) if mask_pii else val

        raw_phone = self.phone or (self.user.phone_enc if self.user else None)
        raw_email = self.email or (self.user.email if self.user else None)

        return {
            "id": self.id,
            "user_id": self.user_id,
            "full_name": self.user.full_name if self.user else None,
            "role": self.user.role.name if (self.user and self.user.role) else None,
            "institutional_id": self.user.institutional_id if self.user else None,
            "chip_card_number": _maybe_mask(self.chip_card_number),
            "student_number": _maybe_mask(self.student_number),
            "study_number": _maybe_mask(self.study_number),
            "birth_date": _maybe_mask(self.birth_date),
            "place_of_birth": self.place_of_birth,
            "personal_id_number": _maybe_mask(self.personal_id_number),
            "id_card_number": _maybe_mask(self.id_card_number),
            "passport_number": _maybe_mask(self.passport_number),
            "citizenship": self.citizenship or "Slovenská republika (SR)",
            "marital_status": self.marital_status or "Slobodný / Slobodná",
            "health_status": self.health_status or "Spôsobilý na štúdium (Class A - bez obmedzení)",
            "permanent_address": _maybe_mask(self.permanent_address, tail=6),
            "correspondence_address": _maybe_mask(self.correspondence_address, tail=6),
            "phone": _maybe_mask(raw_phone),
            "email": _maybe_mask(raw_email),
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
