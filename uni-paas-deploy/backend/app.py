"""
backend/app.py
MAIS Flask Application Factory (TUKE KPI Student PaaS / Coolify Edition)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• ProxyFix middleware supporting Coolify Traefik -> Apache -> Flask hop chain
• Fault-isolated blueprint registration (a broken module never kills the core)
• Module maintenance-mode guard (per-blueprint before_request hook)
• Flask-Limiter shared Redis rate limiting
• Global Default-Deny RBAC+ABAC & strict Content-Type guards
• GET /health/ready → database + AI engine + all 5 module statuses
• GET /openapi.json → dynamic OpenAPI 3.0.3 schema covering all API & health routes
"""
import logging
import re
import time

import httpx
from flask import Flask, jsonify
from flask_cors import CORS
from sqlalchemy import text
from werkzeug.middleware.proxy_fix import ProxyFix

from config import get_config
from core.database import init_db, db
from core.errors import register_error_handlers
from core.module_registry import registry
from core.limiter import limiter
from core.security import register_default_deny_guard, require_auth
from core.migrations import ensure_schema_redundancy

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ── Boot timestamp (used by /health/ready) ───────────────────────────────────
_BOOT_TIME = time.time()

_PATH_PARAM_RE = re.compile(r"<(?:([a-zA-Z_][a-zA-Z0-9_]*):)?([a-zA-Z_][a-zA-Z0-9_]*)>")
_CONVERTER_TYPE_MAP = {
    "int": "integer",
    "float": "number",
    "string": "string",
    "path": "string",
    "uuid": "string",
}


def _build_openapi_spec(app: Flask) -> dict:
    """Dynamically builds an OpenAPI 3.0.3 specification from registered Flask routes."""
    paths: dict[str, dict] = {}
    allowed_methods = {"GET", "POST", "PUT", "PATCH", "DELETE"}

    for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
        if rule.endpoint == "static":
            continue
        if not (
            rule.rule.startswith("/api/")
            or rule.rule in ("/health/ready", "/openapi.json")
        ):
            continue

        params = []

        def _replace_param(match: re.Match) -> str:
            converter = match.group(1) or "string"
            name = match.group(2)
            params.append({
                "name": name,
                "in": "path",
                "required": True,
                "schema": {"type": _CONVERTER_TYPE_MAP.get(converter, "string")},
            })
            return f"{{{name}}}"

        openapi_path = _PATH_PARAM_RE.sub(_replace_param, rule.rule)
        view_func = app.view_functions.get(rule.endpoint)
        is_public = (not rule.rule.startswith("/api/")) or bool(
            getattr(view_func, "_mais_is_public", False)
        )
        roles = list(getattr(view_func, "_mais_roles", []) or [])
        doc = (getattr(view_func, "__doc__", None) or "").strip()
        summary = doc.splitlines()[0].strip() if doc else rule.endpoint.replace("_", " ").title()

        if rule.rule.startswith("/api/"):
            parts = rule.rule.split("/")
            tag = parts[2] if len(parts) > 2 else "core"
        else:
            tag = "system"

        path_item = paths.setdefault(openapi_path, {})
        for method in sorted((rule.methods or set()) & allowed_methods):
            m_low = method.lower()
            operation: dict = {
                "tags": [tag],
                "summary": summary,
                "operationId": f"{m_low}_{rule.endpoint.replace('.', '_')}",
                "responses": {
                    "200": {"description": "Successful response"},
                },
            }
            if params:
                operation["parameters"] = list(params)

            if is_public:
                operation["security"] = []
            else:
                sec: list[dict] = [{"SessionCookie": []}]
                if m_low in ("post", "put", "patch", "delete"):
                    sec.append({"CsrfToken": []})
                operation["security"] = sec
                operation["responses"]["401"] = {"description": "Authentication required or session invalid"}
                operation["responses"]["403"] = {"description": "RBAC, ABAC, or CSRF authorization denied"}
                if roles:
                    operation["x-required-roles"] = roles

            path_item[m_low] = operation

    return {
        "openapi": "3.0.3",
        "info": {
            "title": "TUKE MAIS API",
            "version": "1.0.0",
            "description": (
                "Modular Academic Information System (Technical University of Košice) REST API. "
                "Zero-trust endpoints require signed HttpOnly session cookie (mais_session) and "
                "double-submit X-CSRF-Token header on state-changing requests."
            ),
        },
        "servers": [{"url": "/"}],
        "components": {
            "securitySchemes": {
                "SessionCookie": {
                    "type": "apiKey",
                    "in": "cookie",
                    "name": "mais_session",
                },
                "CsrfToken": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-CSRF-Token",
                },
            }
        },
        "paths": paths,
    }


def create_app(config_class=None):
    app = Flask(__name__)

    # ── Config ────────────────────────────────────────────────────────────────
    cfg = config_class or get_config()
    app.config.from_object(cfg)
    app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024

    # Trust upstream reverse proxy hops (Coolify Traefik -> Apache -> Flask = 2)
    proxy_hops = int(app.config.get("PROXY_HOPS", 2))
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxy_hops, x_proto=1, x_host=1, x_port=1)

    # ── Extensions ────────────────────────────────────────────────────────────
    cors_origins = app.config.get("CORS_ORIGINS", ["https://localhost:18443", "https://127.0.0.1:18443"])
    CORS(app, resources={r"/api/*": {"origins": cors_origins}}, supports_credentials=True)
    init_db(app)
    ensure_schema_redundancy(app)

    limiter.init_app(app)
    register_error_handlers(app)

    # ── Apply boot-time maintenance flags from config ─────────────────────────
    _flag_map = {
        "iam": "MODULE_IAM_MAINTENANCE",
        "academics": "MODULE_ACADEMICS_MAINTENANCE",
        "exams": "MODULE_EXAMS_MAINTENANCE",
        "finance": "MODULE_FINANCE_MAINTENANCE",
        "ai_bot": "MODULE_AI_BOT_MAINTENANCE",
    }
    for mod, flag in _flag_map.items():
        if app.config.get(flag, False):
            registry.set_maintenance(mod)

    # ── Fault-isolated blueprint registration ─────────────────────────────────
    _register_blueprints(app)

    # ── Core routes ───────────────────────────────────────────────────────────
    _register_core_routes(app)

    # ── Register Global Default-Deny & Strict Content-Type Security Guards ────
    register_default_deny_guard(app)

    logger.info(
        "[MAIS] Application factory complete. Uptime clock started at %.0f", _BOOT_TIME
    )
    return app


# ─────────────────────────────────────────────────────────────────────────────
# Blueprint registration – each module in its own try/except
# ─────────────────────────────────────────────────────────────────────────────

def _register_blueprints(app: Flask):
    modules = [
        ("iam", "modules.iam", "/api/iam"),
        ("academics", "modules.academics", "/api/academics"),
        ("exams", "modules.exams", "/api/exams"),
        ("finance", "modules.finance", "/api/finance"),
        ("ai_bot", "modules.ai_bot", "/api/ai-bot"),
    ]

    for mod_name, import_path, url_prefix in modules:
        try:
            module = __import__(import_path, fromlist=["blueprint"])
            bp = module.blueprint

            if not getattr(bp, "_maintenance_guard_attached", False):
                bp.before_request(registry.maintenance_guard(mod_name))
                bp._maintenance_guard_attached = True

            app.register_blueprint(bp, url_prefix=url_prefix)
            registry.set_online(mod_name)
            logger.info("[MAIS] Module '%s' registered at %s", mod_name, url_prefix)

        except Exception as exc:  # noqa: BLE001
            registry.set_degraded(mod_name)
            logger.error(
                "[MAIS] Module '%s' FAILED to register – marked DEGRADED: %s",
                mod_name, exc,
            )


# ─────────────────────────────────────────────────────────────────────────────
# Core health, OpenAPI, search, and notification routes
# ─────────────────────────────────────────────────────────────────────────────

def _register_core_routes(app: Flask):

    @app.get("/health/ready")
    def health_ready():
        """Readiness probe reporting database, AI engine, and module statuses."""
        db_status = "CONNECTED"
        try:
            with db.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as db_exc:  # noqa: BLE001
            logger.error("[health] DB check failed: %s", db_exc)
            db_status = "DISCONNECTED"

        ai_status = "ONLINE"
        ollama_host = app.config.get("OLLAMA_HOST", "http://ollama:11434")
        try:
            resp = httpx.get(f"{ollama_host}/api/tags", timeout=2.0)
            if not resp.is_success:
                ai_status = "DEGRADED"
        except Exception:  # noqa: BLE001
            ai_status = "DEGRADED"

        payload = {
            "status": "READY",
            "uptime_s": round(time.time() - _BOOT_TIME, 1),
            "database": db_status,
            "ai_engine": ai_status,
            "modules": registry.all_statuses(),
        }
        return jsonify(payload), 200

    @app.get("/openapi.json")
    def openapi_spec():
        """Returns the OpenAPI 3.0.3 schema for all registered MAIS API endpoints."""
        return jsonify(_build_openapi_spec(app)), 200

    @app.get("/api/search")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def global_search():
        """Global search across courses, rooms, and notices."""
        from flask import request
        q = (request.args.get("q") or "").strip()
        if not q or len(q) < 2:
            return jsonify(results={"courses": [], "rooms": [], "notices": []}), 200

        with db.engine.connect() as conn:
            courses = conn.execute(
                text("SELECT id, code, title, credits FROM courses WHERE (code LIKE :q OR title LIKE :q) AND is_archived = 0 LIMIT 10"),
                {"q": f"%{q}%"}
            ).mappings().all()

            rooms = conn.execute(
                text("SELECT id, room_number, building, capacity, room_type FROM rooms WHERE room_number LIKE :q OR building LIKE :q LIMIT 5"),
                {"q": f"%{q}%"}
            ).mappings().all()

            notices = conn.execute(
                text("""
                    SELECT n.id, n.title, n.body AS content, n.body,
                           COALESCE(d.code, 'ALL') AS department_code,
                           COALESCE(d.code, 'GENERAL') AS priority,
                           n.created_at
                    FROM notices n
                    LEFT JOIN departments d ON n.department_id = d.id
                    WHERE n.title LIKE :q OR n.body LIKE :q
                    ORDER BY n.created_at DESC
                    LIMIT 5
                """),
                {"q": f"%{q}%"}
            ).mappings().all()

            return jsonify(results={
                "courses": [dict(c) for c in courses],
                "rooms": [dict(r) for r in rooms],
                "notices": [dict(n) for n in notices],
            }), 200

    @app.get("/api/notifications")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def get_user_notifications():
        """Lists the authenticated user's latest notifications."""
        from flask import g
        with db.engine.connect() as conn:
            rows = conn.execute(
                text("SELECT id, title, message AS body, message, notification_type, is_read, created_at FROM notifications WHERE user_id = :uid ORDER BY created_at DESC LIMIT 20"),
                {"uid": g.current_user_id}
            ).mappings().all()
            notifs = [dict(r) for r in rows]
            unread_count = sum(1 for n in notifs if not n.get("is_read"))
            return jsonify(notifications=notifs, unread_count=unread_count), 200

    @app.patch("/api/notifications/<int:notification_id>/read")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def mark_notification_read(notification_id: int):
        """Marks a single notification as read."""
        from flask import g
        with db.engine.connect() as conn:
            conn.execute(
                text("UPDATE notifications SET is_read = 1 WHERE id = :id AND user_id = :uid"),
                {"id": notification_id, "uid": g.current_user_id}
            )
            conn.commit()
            return jsonify(status="SUCCESS"), 200

    @app.post("/api/notifications/mark-all-read")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def mark_all_notifications_read():
        """Marks all notifications for the current user as read."""
        from flask import g
        with db.engine.connect() as conn:
            conn.execute(
                text("UPDATE notifications SET is_read = 1 WHERE user_id = :uid"),
                {"uid": g.current_user_id}
            )
            conn.commit()
            return jsonify(status="SUCCESS"), 200
