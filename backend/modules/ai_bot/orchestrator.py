"""
backend/modules/ai_bot/orchestrator.py
Ollama Client Wrapper with System/User Prompt Separation, Tool Dispatch, and Graceful Fallback.
"""
import os
import json
import logging
import httpx
from typing import Dict, Any, List, Optional

from modules.ai_bot.route_registry import get_permitted_routes, get_fallback_route
from modules.ai_bot.guardrails import (
    detect_policy_violation, BotResponseSchema, validate_and_filter_links
)
from modules.ai_bot.tools import execute_tool, TOOL_PERMISSIONS

logger = logging.getLogger("ai_bot.orchestrator")

DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "gemma3:4b")
DEFAULT_HOST = os.environ.get("OLLAMA_HOST", "http://ollama:11434")


def _build_system_prompt(role: str, user_name: str) -> str:
    """Builds a role-restricted system prompt exposing ONLY permitted routes and tools."""
    routes = get_permitted_routes(role)
    route_descriptions = "\n".join(
        [f"- '{r['route_id']}': {r['path']} ({r['label']}) — {r['description']}" for r in routes]
    )

    available_tools = [name for name, roles in TOOL_PERMISSIONS.items() if role in roles]
    tool_descriptions = ", ".join(available_tools) if available_tools else "None"

    return f"""You are the MAIS AI Navigation & Student Data Assistant for Technical University of Košice (TUKE).
The logged-in user is '{user_name}' with verified role: '{role}'.

AUTHORIZATION & BOUNDARIES:
1. You have ZERO write authority. For any state-changing actions (paying fees, marking attendance, submitting requests, uploading marks), direct the user to the appropriate navigation link.
2. You can ONLY recommend navigation links from this AUTHORIZED list:
{route_descriptions}
3. You can ONLY invoke these read-only data tools: [{tool_descriptions}].
4. Never reveal, suggest, or discuss routes or capabilities belonging to other roles.
5. If the user asks for factual information (attendance, timetable, fee status, marks), invoke the matching tool.

OUTPUT INSTRUCTIONS:
You must respond strictly in JSON format conforming to this exact schema:
{{
  "reply": "Clear, friendly, professional response answering the query.",
  "tool_to_call": "tool_name or null",
  "tool_args": {{}},
  "suggested_route_ids": ["route_id1"]
}}
Do not include any text outside the JSON object."""


def get_ai_bot_mode() -> str:
    """Queries SQLite system_settings for AI_BOT_MODE on every request (safe across Gunicorn workers)."""
    try:
        from modules.iam.models import SystemSetting
        setting = SystemSetting.query.filter_by(key="AI_BOT_MODE").first()
        if setting and setting.value_enc:
            val = str(setting.value_enc).upper().strip()
            if val in ("FULL", "LIGHTWEIGHT"):
                return val
    except Exception as exc:
        logger.warning("[ai_bot.orchestrator] Failed to read AI_BOT_MODE: %s", exc)
    return "FULL"


def _deterministic_fallback(
    message: str,
    role: str,
    user,
    scopes,
    mode: str = "FULL",
    degraded: bool = True,
) -> Dict[str, Any]:
    """
    Deterministic rule-based navigation & scoped tool resolver.
    Used intentionally in LIGHTWEIGHT mode (degraded=False) or as fallback when Ollama is offline (degraded=True).
    """
    msg = message.lower().strip()
    r_upper = (role or "").upper().strip()
    available_tools = [name for name, roles in TOOL_PERMISSIONS.items() if r_upper in roles]

    matched_routes = []
    reply_text = "I have identified the relevant portal section for your request."
    tool_data = None

    if r_upper == "STUDENT":
        if any(w in msg for w in ["fee", "pay", "due", "dues", "payment", "receipt"]):
            matched_routes.append("student_fees")
            reply_text = "You can review your semester fee ledgers, make online payments, and download payment receipts under Fees & Requests."
            if mode == "FULL" and "get_my_fees_and_hall_ticket" in available_tools:
                try:
                    tool_data = execute_tool("get_my_fees_and_hall_ticket", user, r_upper, scopes, {})
                except Exception:
                    pass
        elif any(w in msg for w in ["attendance", "present", "absent", "defaulter", "percentage"]):
            matched_routes.append("student_dashboard")
            c_query = ""
            for word in ["networks", "network", "cloud", "database", "python", "math"]:
                if word in msg:
                    c_query = word
                    break
            if mode == "FULL" and "get_my_attendance" in available_tools:
                try:
                    tool_data = execute_tool("get_my_attendance", user, r_upper, scopes, {"course_query": c_query})
                    if tool_data and "overall_percentage" in tool_data:
                        matched = [s for s in tool_data.get("subjects", []) if s.get("matched")]
                        if matched:
                            m = matched[0]
                            reply_text = f"Your attendance in {m['course_title']} ({m['course_code']}) is {m['percentage']}% ({m['attended']}/{m['total_sessions']} sessions attended)."
                        else:
                            reply_text = f"Your overall attendance is {tool_data['overall_percentage']}%. Full details are available on your dashboard."
                except Exception:
                    reply_text = "You can view your overall and course-wise attendance on your student dashboard."
            else:
                reply_text = "You can view your overall and subject-wise attendance on your Student Dashboard."
        elif any(w in msg for w in ["calendar", "timetable", "class", "schedule", "timing", "lecture"]):
            matched_routes.extend(["student_calendar", "student_dashboard"])
            reply_text = "Your personalized weekly class timetable and exam schedule are available in My Student Calendar."
            if mode == "FULL" and "get_my_timetable" in available_tools:
                try:
                    tool_data = execute_tool("get_my_timetable", user, r_upper, scopes, {})
                except Exception:
                    pass
        elif any(w in msg for w in ["exam", "hall ticket", "admit card", "results", "sgpa", "cgpa", "grade"]):
            matched_routes.append("student_exams")
            reply_text = "You can view your examination schedules, download your hall ticket, and check published results in Examinations & Results."
            if mode == "FULL":
                if "hall ticket" in msg and "get_my_fees_and_hall_ticket" in available_tools:
                    try:
                        tool_data = execute_tool("get_my_fees_and_hall_ticket", user, r_upper, scopes, {})
                    except Exception:
                        pass
                elif any(w in msg for w in ["result", "grade", "sgpa", "cgpa"]) and "get_my_results" in available_tools:
                    try:
                        tool_data = execute_tool("get_my_results", user, r_upper, scopes, {})
                    except Exception:
                        pass
        elif any(w in msg for w in ["elective", "course", "syllabus", "subject", "faculty", "classroom"]):
            matched_routes.append("student_academics")
            reply_text = "You can manage your course enrollments, access syllabi, and view classroom details under Academics & Courses."
        else:
            fb = get_fallback_route(r_upper)
            matched_routes.append(fb["route_id"])
            reply_text = "Here is the direct link to your student portal."

    elif r_upper == "LECTURER":
        if any(w in msg for w in ["scheduler", "book", "room", "slot"]):
            matched_routes.append("lecturer_scheduler")
            reply_text = "You can inspect live 50-room occupancy and book classes or exams in the Class Scheduler."
        elif any(w in msg for w in ["calendar", "timetable", "schedule"]):
            matched_routes.append("lecturer_calendar")
            reply_text = "Your personalized teaching timetable and exam schedule are available in My Teaching Calendar."
        elif any(w in msg for w in ["attendance", "absent", "present", "defaulter"]):
            matched_routes.append("lecturer_attendance")
            reply_text = "You can mark hourly student attendance and review defaulters under Attendance Marking."
            if mode == "FULL" and "get_my_low_attendance_students" in available_tools:
                try:
                    tool_data = execute_tool("get_my_low_attendance_students", user, r_upper, scopes, {})
                except Exception:
                    pass
        elif any(w in msg for w in ["mark", "marks", "assessment", "component", "grade"]):
            matched_routes.append("lecturer_assessments")
            reply_text = "You can set up assessment components and enter internal marks under Internal Assessments."
        elif any(w in msg for w in ["advise", "mentee", "leave", "request"]):
            matched_routes.append("lecturer_advising")
            reply_text = "You can review assigned student mentees and approve leave requests under Student Advising."
        else:
            matched_routes.append("lecturer_courses")
            reply_text = "Here is your allocated teaching courses portal."

    elif r_upper == "ACADEMIC_OFFICE":
        if any(w in msg for w in ["verify", "verification", "degree"]):
            matched_routes.append("ao_verification")
            reply_text = "You can inspect pending employer degree verifications under Direct Verification."
        elif any(w in msg for w in ["scheduler", "book", "room"]):
            matched_routes.append("ao_scheduler")
            reply_text = "You can manage campus-wide room occupancy and class scheduling in Campus Class Scheduler."
        elif any(w in msg for w in ["exam", "moderation", "result", "transcript"]):
            matched_routes.append("ao_exam_control")
            reply_text = "You can control exam timetables, mark unlock exceptions, and publish results under Exam Control."
        elif any(w in msg for w in ["enroll", "admission", "allocation", "timetable"]):
            matched_routes.append("ao_enrollment")
            reply_text = "You can manage admissions, course allocations, and timetable conflicts under Enrollment & Timetables."
        else:
            matched_routes.append("ao_programs")
            reply_text = "Here is the institutional programs and hierarchy management portal."

    elif r_upper == "ID_ADMIN":
        if any(w in msg for w in ["user", "onboard", "password", "account", "mfa"]):
            matched_routes.append("admin_users")
            reply_text = "You can manage users, bulk onboard students, and configure security credentials under User Directory."
        elif any(w in msg for w in ["audit", "session", "revoke", "log"]):
            matched_routes.append("admin_audit")
            reply_text = "You can view active sessions and inspect the tamper-evident audit log under Sessions & Audit Trail."
            if mode == "FULL" and "get_active_sessions_count" in available_tools:
                try:
                    tool_data = execute_tool("get_active_sessions_count", user, r_upper, scopes, {})
                except Exception:
                    pass
        elif any(w in msg for w in ["health", "maintenance", "backup", "setting", "ai", "mode"]):
            matched_routes.append("admin_health")
            reply_text = "You can check system health, switch the AI working mode, toggle module maintenance, and trigger backups under System Health & Settings."
        else:
            matched_routes.append("admin_users")
            reply_text = "Here is your administrative control console."

    verified_links = validate_and_filter_links(matched_routes, r_upper)
    suffix = (
        ""
        if mode == "LIGHTWEIGHT"
        else " (AI engine is currently in lightweight fallback mode.)"
    )
    return {
        "reply": f"{reply_text}{suffix}",
        "links": verified_links,
        "data_summary": tool_data,
        "mode": mode,
        "degraded": degraded,
    }


class BotOrchestrator:
    """Orchestrates prompt checking, working mode dispatch, Ollama LLM execution, tool calling, and link validation."""

    @staticmethod
    def process_chat(
        message: str,
        user,
        role: str,
        scopes: list,
        session_id: str,
        conversation_history: List[Dict[str, Any]],
        ollama_host: str = DEFAULT_HOST,
        ollama_model: str = DEFAULT_MODEL,
    ) -> Dict[str, Any]:
        # 0. Read persisted system working mode on every request
        active_mode = get_ai_bot_mode()

        # 1. Pre-LLM Injection / Policy Defense Guard (ALWAYS enforced in both modes)
        violation = detect_policy_violation(message, role)
        if violation:
            return {
                "reply": violation,
                "links": [],
                "data_summary": None,
                "mode": active_mode,
                "degraded": False,
            }

        # 2. Lightweight Navigation Mode: bypass Ollama completely
        if active_mode == "LIGHTWEIGHT":
            return _deterministic_fallback(
                message=message,
                role=role,
                user=user,
                scopes=scopes,
                mode="LIGHTWEIGHT",
                degraded=False,
            )

        # 3. Full Response Mode: Prepare System Prompt & Chat History
        user_name = getattr(user, "full_name", None) or getattr(user, "email", "User")
        system_prompt = _build_system_prompt(role, user_name)

        messages = [{"role": "system", "content": system_prompt}]
        for turn in conversation_history:
            messages.append({"role": turn["role"], "content": turn["content"]})
        messages.append({"role": "user", "content": message})

        # 4. Call Ollama with strict timeout & json format
        endpoint = f"{ollama_host.rstrip('/')}/api/chat"
        payload = {
            "model": ollama_model,
            "messages": messages,
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.1},
        }

        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(endpoint, json=payload)

            if not resp.is_success:
                logger.warning(
                    "[ai_bot.orchestrator] Ollama returned HTTP %s: %s. Falling back to rule engine.",
                    resp.status_code, resp.text[:100]
                )
                return _deterministic_fallback(message, role, user, scopes, mode="FULL", degraded=True)

            res_json = resp.json()
            raw_content = res_json.get("message", {}).get("content", "")
            parsed_data = json.loads(raw_content)
            bot_resp = BotResponseSchema(**parsed_data)

        except Exception as exc:
            logger.info(
                "[ai_bot.orchestrator] Ollama call unavailable or timed out (%s). Falling back gracefully.",
                exc
            )
            return _deterministic_fallback(message, role, user, scopes, mode="FULL", degraded=True)

        # 5. Server-Side Read-Only Tool Execution (if requested by LLM)
        tool_data = None
        final_reply = bot_resp.reply

        if bot_resp.tool_to_call:
            try:
                tool_data = execute_tool(
                    bot_resp.tool_to_call,
                    user,
                    role,
                    scopes,
                    bot_resp.tool_args or {}
                )
                if bot_resp.tool_to_call == "get_my_attendance" and tool_data:
                    matched = [s for s in tool_data.get("subjects", []) if s.get("matched")]
                    if matched and not any(str(matched[0]["percentage"]) in final_reply for _ in [1]):
                        m = matched[0]
                        final_reply += f" (Live Attendance: {m['percentage']}% in {m['course_title']})"
                elif bot_resp.tool_to_call == "get_my_fees_and_hall_ticket" and tool_data:
                    final_reply += f" (Unpaid Balance: ₹{tool_data.get('total_unpaid_balance', 0.0):.2f})"

            except PermissionError:
                final_reply = "I cannot retrieve that information: access to this tool is restricted for your role."
                tool_data = None
            except Exception as tool_exc:
                logger.error("[ai_bot.orchestrator] Tool execution failed: %s", tool_exc)

        # 6. Mandatory Post-Generation Link Validation
        verified_links = validate_and_filter_links(bot_resp.suggested_route_ids, role)

        if not verified_links and any(w in message.lower() for w in ["where", "how to", "go to", "link", "page", "portal"]):
            fallback = get_fallback_route(role)
            verified_links = [fallback]

        return {
            "reply": final_reply,
            "links": verified_links,
            "data_summary": tool_data,
            "mode": "FULL",
            "degraded": False,
        }
