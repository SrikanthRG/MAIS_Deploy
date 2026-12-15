"""
backend/modules/academics/__init__.py
Module 2 – Academics (hierarchy, courses, enrollments, attendance, timetable)
"""
from .routes import blueprint
from . import models, services, schemas, abac

__all__ = ["blueprint", "models", "services", "schemas", "abac"]
