"""
backend/modules/iam/__init__.py
Module 1 – Identity & Access Management (IAM)
"""
from .routes import blueprint
from . import models, services

__all__ = ["blueprint", "models", "services"]
