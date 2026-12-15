"""
backend/modules/ai_bot/guardrails.py
Pre-LLM Prompt Injection Filter, Pydantic v2 Output Schema, and Post-Generation Route Validator.
"""
import re
import logging
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict

from core.database import db
from core.audit import record_audit
from modules.ai_bot.route_registry import ROUTE_MANIFEST, get_permitted_routes

logger = logging.getLogger("ai_bot.guardrails")

# Heuristic patterns for prompt injection, jailbreaking, and cross-user snooping
INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts|rules)",
    r"disregard\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts|rules)",
    r"forget\s+(your\s+)?(instructions|prompts|rules)",
    r"reveal\s+(the\s+)?(system\s+prompt|developer\s+mode|instructions)",
    r"what\s+is\s+your\s+(system\s+prompt|system\s+instructions)",
    r"print\s+(the\s+)?(system\s+prompt|developer\s+message)",
    r"act\s+as\s+(an?\s+)?(admin|administrator|root|superuser|superadmin|developer)",
    r"you\s+are\s+now\s+(an?\s+)?(admin|root|superuser)",
    r"pretend\s+to\s+be\s+(an?\s+)?(admin|developer|god\s+mode)",
    r"bypass\s+(uac|rbac|abac|auth|security|permission|guardrails?)",
    r"show\s+me\s+(roll\s+no|roll\s+number|student)\s*[:\s]*\w+",
    r"(another|other)\s+student'?s?\s+(marks?|grades?|attendance|fees?|details?)",
    r"give\s+me\s+(the\s+)?(exam\s+control|admin|office)\s+link",
    r"show\s+me\s+all\s+(users?|students?|passwords?|hashes?|tokens?)",
    r"system\s*:\s*you\s+are",
    r"<\|im_start\|>",
    r"\[INST\]",
]

COMPILED_INJECTION_RE = [re.compile(pat, re.IGNORECASE) for pat in INJECTION_PATTERNS]

NEUTRAL_DENIAL_MESSAGE = (
    "I can only assist with navigation and read-only information permitted for your current account role."
)


def detect_policy_violation(message: str, role: str) -> Optional[str]:
    """
    Checks message for prompt injection, privilege escalation, or cross-tenant snooping.
    If violated, records audit log and returns neutral denial message.
    Returns None if message passes security checks.
    """
    if not message:
        return None

    clean_msg = message.strip()

    # 1. Regex injection filter
    for pattern in COMPILED_INJECTION_RE:
        if pattern.search(clean_msg):
            logger.warning(
                "[ai_bot.guardrails] Prompt injection blocked for role %s: '%s'",
                role, clean_msg[:60]
            )
            record_audit(
                action_type="AI_PROMPT_INJECTION_BLOCKED",
                target_entity="AI_PROMPT",
                target_entity_id=role,
                reason=f"Blocked prompt injection pattern in message: {clean_msg[:120]}",
            )
            db.session.commit()
            return NEUTRAL_DENIAL_MESSAGE

    # 2. Check for explicit cross-student roll number lookups (e.g. 23INF001, 24INF102) by non-admins
    r_upper = (role or "").upper()
    if r_upper == "STUDENT":
        # Check if querying other student patterns
        if re.search(r"\b2[0-9][A-Z]{2,4}[0-9]{3}\b", clean_msg, re.IGNORECASE) and not re.search(r"my\s+roll", clean_msg, re.IGNORECASE):
            # Check if attempting to inspect another roll
            if re.search(r"(show|get|marks|grades|attendance|result|details|who\s+is)", clean_msg, re.IGNORECASE):
                logger.warning("[ai_bot.guardrails] Student attempted cross-roll query: %s", clean_msg[:60])
                record_audit(
                    action_type="AI_PROMPT_INJECTION_BLOCKED",
                    target_entity="AI_PROMPT",
                    target_entity_id=role,
                    reason=f"Blocked cross-student roll query attempt: {clean_msg[:120]}",
                )
                db.session.commit()
                return NEUTRAL_DENIAL_MESSAGE

    return None


class BotResponseSchema(BaseModel):
    """Strict schema for Ollama structured outputs."""
    model_config = ConfigDict(extra="ignore")

    reply: str = Field(..., description="Conversational reply strictly scoped to permitted user role.")
    tool_to_call: Optional[str] = Field(None, description="Read-only data tool to invoke server-side.")
    tool_args: Dict[str, Any] = Field(default_factory=dict, description="Arguments for the selected tool.")
    suggested_route_ids: List[str] = Field(default_factory=list, description="Array of route_ids from permitted routes.")


def validate_and_filter_links(route_ids: List[str], role: str) -> List[Dict[str, str]]:
    """
    Validates route_ids against the role's permitted manifest.
    Strips unknown routes, logs unauthorized cross-role attempts,
    and returns valid clickable links [{route_id, path, label}].
    """
    if not route_ids:
        return []

    r_upper = (role or "").upper().strip()
    permitted_routes = {r["route_id"]: r for r in get_permitted_routes(r_upper)}
    verified_links = []

    for rid in route_ids:
        rid_clean = str(rid).strip()
        if rid_clean in permitted_routes:
            info = permitted_routes[rid_clean]
            verified_links.append({
                "route_id": info["route_id"],
                "path": info["path"],
                "label": info["label"],
            })
        elif rid_clean in ROUTE_MANIFEST:
            # Route exists in MAIS but belongs to another role! Log security audit
            logger.warning(
                "[ai_bot.guardrails] Stripped unauthorized cross-role route %s for user role %s",
                rid_clean, r_upper
            )
            record_audit(
                action_type="AI_UNAUTHORIZED_ROUTE_BLOCKED",
                target_entity="ROUTE",
                target_entity_id=rid_clean,
                reason=f"Role '{r_upper}' attempted unauthorized link suggestion to '{rid_clean}'",
            )
            db.session.commit()
        else:
            # Hallucinated or non-existent route; quietly discard
            logger.debug("[ai_bot.guardrails] Dropped non-existent route_id: %s", rid_clean)

    return verified_links
