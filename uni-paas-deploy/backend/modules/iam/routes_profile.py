"""
backend/modules/iam/routes_profile.py
Profile endpoints for Students, Lecturers, and Administration.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Provides comprehensive academic, civil identification, address, and contact profile.
Strictly enforced: Profiles are READ-ONLY for Students and Lecturers.
Modifications are permitted ONLY for ID_ADMIN and ACADEMIC_OFFICE roles.
All mutations are recorded in the tamper-evident SHA-256 audit log with masked PII.
"""
import logging
from flask import request, jsonify, g
from core.security import require_auth
from core.database import db
from core.audit import record_audit
from modules.iam.models import User, UserProfile
from modules.academics.models import StudentProfile, LecturerProfile

logger = logging.getLogger("iam.routes_profile")


def _get_or_create_default_profile(user: User) -> UserProfile:
    """Helper to retrieve or generate initial synthetic profile defaults for a user."""
    if user.profile:
        return user.profile

    role_name = user.role.name if user.role else "STUDENT"
    is_student = role_name == "STUDENT"
    is_lecturer = role_name == "LECTURER"

    stu = StudentProfile.query.filter_by(user_id=user.id).first() if is_student else None
    lec = LecturerProfile.query.filter_by(user_id=user.id).first() if is_lecturer else None

    roll = stu.roll_number if stu else (lec.staff_code if lec else user.institutional_id)
    card_prefix = "S421" if is_student else ("Z421" if is_lecturer else "A421")
    user_num = user.id % 1000

    new_profile = UserProfile(
        user_id=user.id,
        chip_card_number=f"{card_prefix}00{user_num:04d}{user.id:02d}",
        student_number=roll,
        study_number=f"BC-2023-{user.id:04d}" if is_student else f"EMP-FEI-{user.id:03d}",
        birth_date="14.05.2002" if is_student else "23.08.1978",
        place_of_birth="Košice, Slovenská republika",
        personal_id_number=f"{'020514' if is_student else '780823'}/{1000 + user.id:04d}",
        id_card_number=f"EA{200000 + user.id:06d}",
        passport_number=f"P{70000000 + user.id:08d}",
        citizenship="Slovenská republika (SR)",
        marital_status="Slobodný / Slobodná" if is_student else "Ženatý / Vydatá",
        health_status="Spôsobilý na štúdium (Class A - bez obmedzení)" if is_student else "Zdravotne spôsobilý",
        permanent_address="Letná 9, 042 00 Košice, Slovenská republika",
        correspondence_address="Vysokoškolská 4, Študentský domov TUKE, 040 01 Košice" if is_student else "Letná 9, Kancelária FEI, 042 00 Košice",
        phone=f"+421 905 {100 + user.id:03d} {200 + user.id:03d}",
        email=user.email,
    )
    db.session.add(new_profile)
    db.session.commit()
    return new_profile


def register_profile_routes(blueprint):

    @blueprint.get("/profile")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN", "ADMIN"])
    def get_my_profile():
        """Retrieve the profile for the currently authenticated user."""
        user = User.query.get(g.current_user_id)
        if not user:
            return jsonify(error="NOT_FOUND", message="User account not found."), 404

        profile = _get_or_create_default_profile(user)
        return jsonify(
            profile=profile.to_dict(mask_pii=False),
            can_edit=g.current_role in ("ID_ADMIN", "ACADEMIC_OFFICE", "ADMIN"),
        ), 200

    @blueprint.get("/profile/<int:user_id>")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN", "ADMIN"])
    def get_user_profile(user_id: int):
        """Retrieve profile for a specific user ID. (Self or Admin only)."""
        is_self = g.current_user_id == user_id
        is_admin = g.current_role in ("ID_ADMIN", "ACADEMIC_OFFICE", "ADMIN")

        if not (is_self or is_admin):
            return jsonify(
                error="FORBIDDEN",
                message="You do not have permission to view other users' academic records."
            ), 403

        user = User.query.get(user_id)
        if not user:
            return jsonify(error="NOT_FOUND", message=f"User {user_id} not found."), 404

        profile = _get_or_create_default_profile(user)
        return jsonify(
            profile=profile.to_dict(mask_pii=False),
            can_edit=is_admin,
        ), 200

    @blueprint.patch("/profile/<int:user_id>")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN", "ADMIN"])
    def update_user_profile(user_id: int):
        """
        Update user profile fields.
        STRICTLY RESTRICTED TO ADMINS (ID_ADMIN, ACADEMIC_OFFICE).
        Any student or lecturer attempt is rejected with 403.
        """
        if g.current_role not in ("ID_ADMIN", "ACADEMIC_OFFICE", "ADMIN"):
            return jsonify(
                error="READ_ONLY_PROFILE",
                message="Institutional academic records can only be modified by Academic Administration."
            ), 403

        user = User.query.get(user_id)
        if not user:
            return jsonify(error="NOT_FOUND", message=f"User {user_id} not found."), 404

        profile = _get_or_create_default_profile(user)
        data = request.get_json(silent=True) or {}
        before_state = profile.to_dict(mask_pii=True)

        if "full_name" in data and data["full_name"]:
            user.full_name = str(data["full_name"]).strip()
        if "email" in data and data["email"]:
            user.email = str(data["email"]).strip().lower()

        updatable_fields = [
            "chip_card_number", "student_number", "study_number",
            "birth_date", "place_of_birth", "personal_id_number",
            "id_card_number", "passport_number", "citizenship",
            "marital_status", "health_status", "permanent_address",
            "correspondence_address", "phone", "email"
        ]

        for field in updatable_fields:
            if field in data:
                val = data[field]
                setattr(profile, field, str(val).strip() if val is not None else None)

        try:
            db.session.commit()
            after_audit_state = profile.to_dict(mask_pii=True)
            record_audit(
                action_type="USER_PROFILE_UPDATED",
                target_entity="USER_PROFILE",
                target_entity_id=str(user.id),
                before_state=before_state,
                after_state=after_audit_state,
                actor_user_id=g.current_user_id,
                actor_role=g.current_role,
                reason="Administrative institutional profile modification",
            )
            db.session.commit()
            return jsonify(
                status="SUCCESS",
                message="Profile record successfully updated and verified in audit log.",
                profile=profile.to_dict(mask_pii=False),
            ), 200
        except Exception as exc:
            db.session.rollback()
            logger.error("[profile/update] Failed to update profile: %s", exc)
            return jsonify(error="UPDATE_FAILED", message=str(exc)), 500
