"""
backend/modules/ai_bot/routes.py
Flask Blueprint for Module 5: Session-Scoped, UAC-Adherent AI Navigation & Data Bot.
Mounted at /api/ai-bot with strict RBAC, rate-limiting, and ephemeral session memory.
"""
import logging
import httpx
from flask import Blueprint, request, jsonify, g, current_app
from pydantic import BaseModel, Field, ValidationError

from core.limiter import limiter
from core.security import require_auth
from modules.ai_bot.orchestrator import BotOrchestrator, get_ai_bot_mode
from modules.ai_bot import session_store

logger = logging.getLogger("ai_bot.routes")
blueprint = Blueprint("ai_bot", __name__)


class ChatMessageSchema(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)


# ── Status Endpoint ──────────────────────────────────────────────────────────
@blueprint.get("/status")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
def ai_status():
    mode = get_ai_bot_mode()
    ollama_host = current_app.config.get("OLLAMA_HOST", "http://ollama:11434").rstrip("/")
    ollama_online = False
    try:
        with httpx.Client(timeout=1.5) as client:
            resp = client.get(f"{ollama_host}/api/tags")
            ollama_online = resp.is_success
    except Exception:
        ollama_online = False
    return jsonify(module="ai_bot", status="ONLINE", mode=mode, ollama_online=ollama_online), 200


# ─────────────────────────────────────────────────────────────────────────────
# AI Bot Conversational Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.post("/chat")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
@limiter.limit("20 per minute")
def chat():
    """
    Submits user query to the AI Bot with strict identity injection from server session.
    Returns factual answer, verified deep links, and optional data summary.
    """
    payload = request.get_json(silent=True) or {}
    try:
        data = ChatMessageSchema(**payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 400

    session_id = getattr(g, "current_session_id", None)
    if not session_id:
        return jsonify(error="UNAUTHORIZED", message="Valid session required."), 401

    # Load ephemeral history for this session
    history = session_store.get_history(session_id)

    ollama_host = current_app.config.get("OLLAMA_HOST", "http://ollama:11434")
    ollama_model = current_app.config.get("OLLAMA_MODEL", "gemma3:4b")

    result = BotOrchestrator.process_chat(
        message=data.message,
        user=g.current_user,
        role=g.current_role,
        scopes=g.user_scopes,
        session_id=session_id,
        conversation_history=history,
        ollama_host=ollama_host,
        ollama_model=ollama_model,
    )

    # Store turn strictly in process memory
    timeout_mins = current_app.config.get("SESSION_IDLE_TIMEOUT_MINUTES", 30)
    session_store.add_turn(
        session_id=session_id,
        user_msg=data.message,
        bot_reply=result["reply"],
        timeout_minutes=timeout_mins,
    )

    return jsonify(result), 200


@blueprint.get("/history")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
def get_history():
    """Returns ephemeral conversation history strictly bound to the active session_id."""
    session_id = getattr(g, "current_session_id", None)
    if not session_id:
        return jsonify(messages=[]), 200

    messages = session_store.get_history(session_id)
    return jsonify(messages=messages), 200


@blueprint.delete("/history")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
def delete_history():
    """Immediately clears in-memory conversation history for active session."""
    session_id = getattr(g, "current_session_id", None)
    if session_id:
        session_store.clear_history(session_id)
    return jsonify(message="HISTORY_CLEARED"), 200
