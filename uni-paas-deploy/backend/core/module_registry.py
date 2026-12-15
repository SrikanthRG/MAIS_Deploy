"""
backend/core/module_registry.py
Runtime module-health and maintenance-mode registry.

Each of the 5 MAIS modules (iam, academics, exams, finance, ai_bot) tracks:
  - ONLINE      → fully operational
  - MAINTENANCE → intentionally taken offline (returns HTTP 503)
  - DEGRADED    → failed to register at boot
"""
import os
import json
import logging
from enum import Enum
from flask import jsonify

logger = logging.getLogger(__name__)

if os.path.exists("/app/data"):
    STATUS_FILE = "/app/data/module_status.json"
elif os.path.exists("data"):
    STATUS_FILE = os.path.abspath("data/module_status.json")
else:
    STATUS_FILE = os.path.join(os.path.dirname(__file__), "module_status.json")


class ModuleStatus(str, Enum):
    ONLINE      = "ONLINE"
    MAINTENANCE = "MAINTENANCE"
    DEGRADED    = "DEGRADED"


class ModuleRegistry:
    _MODULES = ("iam", "academics", "exams", "finance", "ai_bot")

    def __init__(self):
        self._status: dict[str, ModuleStatus] = {
            name: ModuleStatus.ONLINE for name in self._MODULES
        }
        self._load_from_disk()

    def _load_from_disk(self):
        try:
            if os.path.exists(STATUS_FILE):
                with open(STATUS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for k, v in data.items():
                        if k in self._MODULES:
                            self._status[k] = ModuleStatus(v)
        except Exception as exc:
            logger.debug("[registry] Failed to load module status: %s", exc)

    def _save_to_disk(self):
        try:
            os.makedirs(os.path.dirname(STATUS_FILE), exist_ok=True)
            with open(STATUS_FILE, "w", encoding="utf-8") as f:
                json.dump({k: v.value for k, v in self._status.items()}, f)
        except Exception as exc:
            logger.debug("[registry] Failed to save module status: %s", exc)

    # ── Status accessors ──────────────────────────────────────────────────────

    def status(self, name: str) -> ModuleStatus:
        self._load_from_disk()
        return self._status.get(name, ModuleStatus.DEGRADED)

    def all_statuses(self) -> dict[str, str]:
        self._load_from_disk()
        return {name: self._status[name].value for name in self._MODULES}

    def set_online(self, name: str):
        self._load_from_disk()
        self._status[name] = ModuleStatus.ONLINE
        self._save_to_disk()
        logger.info("[registry] Module %s → ONLINE", name)

    def set_degraded(self, name: str):
        self._load_from_disk()
        self._status[name] = ModuleStatus.DEGRADED
        self._save_to_disk()
        logger.error("[registry] Module %s → DEGRADED", name)

    def set_maintenance(self, name: str):
        self._load_from_disk()
        self._status[name] = ModuleStatus.MAINTENANCE
        self._save_to_disk()
        logger.warning("[registry] Module %s → MAINTENANCE", name)

    # ── Before-request guard ──────────────────────────────────────────────────

    def maintenance_guard(self, module_name: str):
        """
        Returns a before_request callable that rejects requests with 503
        when the given module is in MAINTENANCE mode.
        """
        def _guard():
            if self.status(module_name) == ModuleStatus.MAINTENANCE:
                return jsonify(
                    error="Service Unavailable",
                    module=module_name,
                    status="MAINTENANCE",
                    message=f"The '{module_name}' module is currently under maintenance. "
                            "Please try again later.",
                ), 503
        return _guard


# Singleton registry – imported by app.py and all blueprints
registry = ModuleRegistry()
