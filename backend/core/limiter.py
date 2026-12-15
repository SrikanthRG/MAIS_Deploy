"""
backend/core/limiter.py
Centralized Flask-Limiter instance for rate-limiting public & authenticated routes.
Uses app.config["RATELIMIT_STORAGE_URI"] (shared Redis in production/Docker, memory:// in TestingConfig).
"""
import os
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

_default_uri = os.getenv("RATELIMIT_STORAGE_URI", "redis://redis:6379/0")

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=_default_uri,
    default_limits=["200 per minute"],
    swallow_errors=True,
)
