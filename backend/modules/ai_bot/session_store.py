"""
backend/modules/ai_bot/session_store.py
Thread-safe, ephemeral in-memory conversation store strictly bound to session_id.
Never writes chat messages or PII to SQLite; auto-purged on logout, idle timeout, or revocation.
"""
import logging
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional

from core.security import register_session_purge_hook

logger = logging.getLogger("ai_bot.session_store")

_STORE_LOCK = threading.RLock()
_STORE: Dict[str, Dict[str, Any]] = {}
MAX_TURNS_PER_SESSION = 10


def _cleanup_expired_locked(now: datetime):
    """Removes expired sessions from memory (must be called with _STORE_LOCK held)."""
    expired_keys = [
        sid for sid, data in _STORE.items()
        if data.get("expires_at") and data["expires_at"] <= now
    ]
    for sid in expired_keys:
        del _STORE[sid]
    if expired_keys:
        logger.debug("[session_store] Purged %d expired conversation sessions", len(expired_keys))


def add_turn(
    session_id: str,
    user_msg: str,
    bot_reply: str,
    timeout_minutes: int = 30
):
    """
    Appends a user/bot interaction turn to the ephemeral conversation store,
    capping at MAX_TURNS_PER_SESSION and updating expires_at.
    """
    if not session_id:
        return

    now = datetime.utcnow()
    with _STORE_LOCK:
        _cleanup_expired_locked(now)

        if session_id not in _STORE:
            _STORE[session_id] = {
                "messages": [],
                "expires_at": now + timedelta(minutes=timeout_minutes),
            }

        entry = _STORE[session_id]
        entry["expires_at"] = now + timedelta(minutes=timeout_minutes)
        entry["messages"].append({"role": "user", "content": user_msg, "timestamp": now.isoformat()})
        entry["messages"].append({"role": "assistant", "content": bot_reply, "timestamp": now.isoformat()})

        # Keep only the last MAX_TURNS_PER_SESSION turns (each turn has 2 messages: user + assistant)
        max_messages = MAX_TURNS_PER_SESSION * 2
        if len(entry["messages"]) > max_messages:
            entry["messages"] = entry["messages"][-max_messages:]


def get_history(session_id: str) -> List[Dict[str, Any]]:
    """Returns the list of ephemeral conversation messages for session_id if active."""
    if not session_id:
        return []

    now = datetime.utcnow()
    with _STORE_LOCK:
        _cleanup_expired_locked(now)

        entry = _STORE.get(session_id)
        if not entry:
            return []
        if entry.get("expires_at") and entry["expires_at"] <= now:
            del _STORE[session_id]
            return []
        return list(entry["messages"])


def clear_history(session_id: str):
    """Clears conversation messages for a session while maintaining thread safety."""
    purge_session(session_id)


def purge_session(session_id: str):
    """
    Purges conversation state immediately upon session logout, idle timeout, or admin revocation.
    Invoked automatically via security core purge hook.
    """
    if not session_id:
        return
    with _STORE_LOCK:
        if session_id in _STORE:
            del _STORE[session_id]
            logger.info("[session_store] Ephemeral memory purged for session %s", session_id[:8])


# Register with central security purge hook on module initialization
register_session_purge_hook(purge_session)
