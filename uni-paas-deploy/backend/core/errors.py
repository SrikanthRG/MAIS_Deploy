"""
backend/core/errors.py
Standardised JSON error handlers for the MAIS Flask application.
Registered globally in the app factory.
"""
import logging
from flask import jsonify

logger = logging.getLogger(__name__)


def _json_error(code: int, name: str, description: str):
    return jsonify(error=name, message=description, status=code), code


def register_error_handlers(app):
    @app.errorhandler(400)
    def bad_request(e):
        return _json_error(400, "Bad Request", str(e.description))

    @app.errorhandler(401)
    def unauthorized(e):
        return _json_error(401, "Unauthorized", "Authentication is required.")

    @app.errorhandler(403)
    def forbidden(e):
        return _json_error(403, "Forbidden", "You do not have permission to access this resource.")

    @app.errorhandler(404)
    def not_found(e):
        return _json_error(404, "Not Found", "The requested resource was not found.")

    @app.errorhandler(409)
    def conflict(e):
        return _json_error(409, "Conflict", str(e.description))

    @app.errorhandler(429)
    def too_many_requests(e):
        return _json_error(429, "Too Many Requests", "Rate limit exceeded. Please slow down.")

    @app.errorhandler(500)
    def internal_error(e):
        logger.exception("Unhandled server error: %s", e)
        return _json_error(500, "Internal Server Error", "An unexpected error occurred.")

    @app.errorhandler(503)
    def service_unavailable(e):
        return _json_error(503, "Service Unavailable", str(e.description))
