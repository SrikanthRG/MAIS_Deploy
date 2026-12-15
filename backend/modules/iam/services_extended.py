"""
Extended services for IAM.
"""
import secrets
from datetime import datetime, timezone
from typing import Optional, Dict, Any

from sqlalchemy import select, and_
from core.database import db
from core.audit import record_audit
from modules.iam.models import User, ImpersonationSession


class ImpersonationService:
    @staticmethod
    def start_impersonation(admin_user_id: int, target_user_id: int, reason: str) -> Dict[str, Any]:
        admin = db.session.get(User, admin_user_id)
        admin_role = admin.role.name if (admin and hasattr(admin.role, 'name')) else ""
        if not admin or admin_role not in ("ID_ADMIN", "ADMIN"):
            raise PermissionError("Only ID Administrators can initiate impersonation sessions.")

        target_user = db.session.get(User, target_user_id)
        if not target_user:
            raise ValueError("Target user not found.")

        target_role = target_user.role.name if hasattr(target_user.role, 'name') else ""
        if target_role in ("ID_ADMIN", "ADMIN"):
            raise PermissionError("Cannot impersonate another administrator.")

        impersonation = ImpersonationSession(
            admin_user_id=admin_user_id,
            target_user_id=target_user_id,
            reason=reason,
            is_active=True,
            started_at=datetime.utcnow()
        )
        db.session.add(impersonation)
        db.session.flush()

        # Session token embeds the impersonation record ID for deterministic retrieval
        session_token = f"imp_{impersonation.id}_{secrets.token_hex(16)}"

        record_audit(
            action_type="USER_IMPERSONATION_STARTED",
            target_entity="USER",
            target_entity_id=target_user_id,
            after_state={
                "admin_id": admin_user_id,
                "target_user_id": target_user_id,
                "target_role": target_role,
                "reason": reason
            },
            actor_user_id=admin_user_id
        )
        db.session.commit()

        username = (target_user.institutional_id or "").lower()
        return {
            "session_token": session_token,
            "target_user": {
                "id": target_user.id,
                "username": username,
                "role": target_role
            },
            "started_at": impersonation.started_at.isoformat()
        }

    @staticmethod
    def stop_impersonation(session_token: str, admin_user_id: int) -> Dict[str, Any]:
        imp_id = None
        if session_token.startswith("imp_"):
            try:
                imp_id = int(session_token.split("_")[1])
            except (IndexError, ValueError):
                pass

        if imp_id:
            imp = db.session.get(ImpersonationSession, imp_id)
        else:
            stmt = select(ImpersonationSession).where(
                and_(
                    ImpersonationSession.admin_user_id == admin_user_id,
                    ImpersonationSession.ended_at.is_(None)
                )
            )
            imp = db.session.execute(stmt).scalars().first()

        if not imp or not imp.is_active:
            raise ValueError("Active impersonation session not found.")

        imp.is_active = False
        imp.ended_at = datetime.utcnow()
        record_audit(
            action_type="USER_IMPERSONATION_ENDED",
            target_entity="USER",
            target_entity_id=imp.target_user_id,
            after_state={
                "admin_id": admin_user_id,
                "target_user_id": imp.target_user_id
            },
            actor_user_id=admin_user_id
        )
        db.session.commit()
        return {"status": "SUCCESS", "message": "Impersonation session ended."}

    @staticmethod
    def get_active_session(session_token: str) -> Optional[Dict[str, Any]]:
        imp_id = None
        if session_token.startswith("imp_"):
            try:
                imp_id = int(session_token.split("_")[1])
            except (IndexError, ValueError):
                pass

        if not imp_id:
            return None

        imp = db.session.get(ImpersonationSession, imp_id)
        if not imp or not imp.is_active or imp.ended_at is not None:
            return None

        target = db.session.get(User, imp.target_user_id)
        target_role = target.role.name if (target and hasattr(target.role, 'name')) else ""
        return {
            "admin_id": imp.admin_user_id,
            "target_user_id": imp.target_user_id,
            "target_username": target.institutional_id.lower() if target else None,
            "target_role": target_role,
            "reason": imp.reason,
            "started_at": imp.started_at.isoformat() if imp.started_at else None
        }
