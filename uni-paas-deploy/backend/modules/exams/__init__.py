"""
backend/modules/exams/__init__.py
Module 3 – Examinations (assessments, marks, results, hall tickets, transcripts)
"""
from core.security import public_endpoint
from flask import jsonify

from . import models, schemas, services, abac, pdf_generator
from .routes import blueprint


@blueprint.get("/status")
@public_endpoint
def exams_module_status():
    return jsonify(module="exams", status="ONLINE", message="Exams module ready.")


__all__ = ["blueprint", "models", "schemas", "services", "abac", "pdf_generator"]
