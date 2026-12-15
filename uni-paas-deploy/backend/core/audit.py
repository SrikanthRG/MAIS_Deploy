"""
backend/core/audit.py
Tamper-Evident Immutable Hash-Chained Audit Service.
Every action in MAIS records an append-only, SHA-256 hash-chained log entry
with PII/credential sanitization and cryptographic verification.
"""
import json
import hashlib
import logging
from datetime import datetime
from flask import g, request, has_request_context

logger = logging.getLogger("audit")

_SENSITIVE_KEYS = {
    "password", "password_hash", "mfa_secret", "mfa_secret_enc",
    "token", "secret", "transaction_ref_enc", "phone_enc", "dob_enc", "address_enc",
    "personal_id_number", "id_card_number", "passport_number",
    "birth_date", "place_of_birth", "permanent_address", "correspondence_address",
    "chip_card_number", "phone",
}

_SENSITIVE_SUBSTRINGS = (
    "password", "secret", "token", "hash",
    "personal_id", "id_card", "passport", "birth_date",
    "permanent_address", "correspondence_address", "chip_card",
)


def _sanitize_dict(data):
    """Recursively strip or mask sensitive fields from audit payload."""
    if isinstance(data, dict):
        sanitized = {}
        for k, v in data.items():
            k_lower = str(k).lower()
            if any(s in k_lower for s in _SENSITIVE_SUBSTRINGS) or k_lower in _SENSITIVE_KEYS:
                sanitized[k] = "***REDACTED***"
            else:
                sanitized[k] = _sanitize_dict(v)
        return sanitized
    elif isinstance(data, list):
        return [_sanitize_dict(item) for item in data]
    return data


def _serialize_state(state) -> str | None:
    if state is None:
        return None
    if isinstance(state, str):
        return state
    sanitized = _sanitize_dict(state)
    return json.dumps(sanitized, sort_keys=True)


def record_audit(
    action_type: str,
    target_entity: str,
    target_entity_id: str | int | None = None,
    before_state: dict | str | None = None,
    after_state: dict | str | None = None,
    reason: str | None = None,
    actor_user_id: int | None = None,
    actor_role: str | None = None,
    source_ip: str | None = None,
):
    """
    Records a tamper-evident, SHA-256 hash-chained audit log entry.
    Automatically resolves actor and source IP from Flask request/g context.
    """
    from modules.iam.models import AuditLog
    from core.database import db

    # 1. Resolve actor and IP from request context if missing
    if actor_user_id is None and has_request_context():
        actor_user_id = getattr(g, "current_user_id", None)
        if actor_user_id is None and hasattr(g, "current_user") and g.current_user:
            actor_user_id = g.current_user.id

    if actor_role is None and has_request_context():
        actor_role = getattr(g, "current_role", None)

    if source_ip is None and has_request_context():
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            source_ip = forwarded.split(",")[0].strip()
        else:
            source_ip = request.remote_addr or "127.0.0.1"
    elif source_ip is None:
        source_ip = "127.0.0.1"

    # 2. Serialize and sanitize states
    before_json = _serialize_state(before_state)
    after_json = _serialize_state(after_state)

    # 3. Look up previous row's entry_hash
    last_entry = AuditLog.query.order_by(AuditLog.id.desc()).first()
    prev_hash = last_entry.entry_hash if last_entry else "GENESIS"

    # 4. Generate timestamp and compute hash chain
    now = datetime.utcnow()
    ts_str = now.isoformat()
    t_id_str = str(target_entity_id) if target_entity_id is not None else ""
    b_str = before_json or ""
    a_str = after_json or ""
    u_id_str = str(actor_user_id) if actor_user_id is not None else ""

    # Hash formula: prev_hash|ts|actor_user_id|action_type|target_entity|target_entity_id|before_json|after_json
    payload = f"{prev_hash}|{ts_str}|{u_id_str}|{action_type}|{target_entity}|{t_id_str}|{b_str}|{a_str}"
    entry_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    log_entry = AuditLog(
        timestamp=now,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action_type=action_type,
        target_entity=target_entity,
        target_entity_id=t_id_str if t_id_str else None,
        source_ip=source_ip,
        before_state=before_json,
        after_state=after_json,
        reason=reason,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
    )

    db.session.add(log_entry)
    db.session.flush()
    logger.debug("[audit] Recorded: %s on %s:%s (hash: %s...)", action_type, target_entity, t_id_str, entry_hash[:12])
    return log_entry


def verify_audit_chain() -> dict:
    """
    Validates the entire audit log hash chain for tamper-evidence.
    Returns: {"valid": bool, "checked_rows": int, "broken_at_id": int | None}
    """
    from modules.iam.models import AuditLog

    logs = AuditLog.query.order_by(AuditLog.id.asc()).all()
    if not logs:
        return {"valid": True, "checked_rows": 0, "broken_at_id": None}

    prev_hash = "GENESIS"
    for i, row in enumerate(logs):
        # Genesis block handling (first row in chain, regardless of autoincrement offset)
        if i == 0 and row.action_type == "SYSTEM_BOOTSTRAP" and row.target_entity_id == "MAIS-ROOT":
            genesis_payload = f"{row.prev_hash}|SYSTEM_BOOTSTRAP|SYSTEM|MAIS-ROOT|127.0.0.1"
            expected_genesis = hashlib.sha256(genesis_payload.encode("utf-8")).hexdigest()
            if row.entry_hash != expected_genesis:
                ts_str = row.timestamp.isoformat() if row.timestamp else ""
                u_id_str = str(row.actor_user_id) if row.actor_user_id is not None else ""
                t_id_str = str(row.target_entity_id) if row.target_entity_id is not None else ""
                b_str = row.before_state or ""
                a_str = row.after_state or ""
                std_calc = hashlib.sha256(f"{row.prev_hash}|{ts_str}|{u_id_str}|{row.action_type}|{row.target_entity}|{t_id_str}|{b_str}|{a_str}".encode("utf-8")).hexdigest()
                if row.entry_hash != std_calc:
                    return {"valid": False, "checked_rows": i, "broken_at_id": row.id}
            prev_hash = row.entry_hash
            continue

        # Standard rows: prev_hash must match the entry_hash of previous row
        if row.prev_hash != prev_hash:
            logger.warning("[audit] Chain broken at ID %s: expected prev_hash %s, got %s", row.id, prev_hash, row.prev_hash)
            return {"valid": False, "checked_rows": i, "broken_at_id": row.id}

        ts_str = row.timestamp.isoformat() if row.timestamp else ""
        u_id_str = str(row.actor_user_id) if row.actor_user_id is not None else ""
        t_id_str = str(row.target_entity_id) if row.target_entity_id is not None else ""
        b_str = row.before_state or ""
        a_str = row.after_state or ""

        expected_hash = hashlib.sha256(
            f"{row.prev_hash}|{ts_str}|{u_id_str}|{row.action_type}|{row.target_entity}|{t_id_str}|{b_str}|{a_str}".encode("utf-8")
        ).hexdigest()

        if row.entry_hash != expected_hash:
            logger.warning("[audit] Entry hash mismatch at ID %s: expected %s, got %s", row.id, expected_hash, row.entry_hash)
            return {"valid": False, "checked_rows": i, "broken_at_id": row.id}

        prev_hash = row.entry_hash

    return {"valid": True, "checked_rows": len(logs), "broken_at_id": None}
