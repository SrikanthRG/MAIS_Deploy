"""
backend/modules/ai_bot/__init__.py
Module 5 – Session-Scoped, UAC-Adherent AI Navigation & Data Bot
"""
from .routes import blueprint
from . import route_registry, session_store, tools, guardrails, orchestrator

__all__ = [
    "blueprint",
    "route_registry",
    "session_store",
    "tools",
    "guardrails",
    "orchestrator",
]
