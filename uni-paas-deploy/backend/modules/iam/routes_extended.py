"""
Extended routes for IAM:
- ID Admin Support Impersonation Session Management
"""
from flask import request, jsonify, g
from core.security import require_auth
from modules.iam.services_extended import ImpersonationService


def register_extended_iam_routes(blueprint):

    @blueprint.post("/impersonate/start")
    @require_auth(roles=["ID_ADMIN", "ADMIN"])
    def start_impersonation():
        data = request.get_json(silent=True) or {}
        target_user_id = data.get("target_user_id")
        reason = data.get("reason", "Administrative troubleshooting")
        if not target_user_id:
            return jsonify(error="INVALID_REQUEST", message="target_user_id is required."), 400
        try:
            res = ImpersonationService.start_impersonation(g.current_user_id, target_user_id, reason)
            return jsonify(res), 200
        except PermissionError as pe:
            return jsonify(error="FORBIDDEN", message=str(pe)), 403
        except ValueError as ve:
            return jsonify(error="NOT_FOUND", message=str(ve)), 404

    @blueprint.post("/impersonate/stop")
    @require_auth(roles=["ID_ADMIN", "ADMIN", "STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def stop_impersonation():
        data = request.get_json(silent=True) or {}
        session_token = data.get("session_token")
        if not session_token:
            return jsonify(error="INVALID_REQUEST", message="session_token is required."), 400
        try:
            res = ImpersonationService.stop_impersonation(session_token, g.current_user_id)
            return jsonify(res), 200
        except ValueError as ve:
            return jsonify(error="NOT_FOUND", message=str(ve)), 404

    @blueprint.get("/impersonate/status")
    @require_auth(roles=["ID_ADMIN", "ADMIN"])
    def get_impersonation_status():
        session_token = request.headers.get("X-Impersonation-Token") or request.args.get("session_token")
        if not session_token:
            return jsonify(active=False), 200
        session_info = ImpersonationService.get_active_session(session_token)
        if not session_info:
            return jsonify(active=False), 200
        return jsonify(active=True, session=session_info), 200
