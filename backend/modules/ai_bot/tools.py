"""
backend/modules/ai_bot/tools.py
Strictly read-only, RBAC/ABAC-enforced live data tools for the AI Assistant.
Tools accept caller identity exclusively from server-injected Flask context (g).
"""
import logging
from datetime import datetime, date
from typing import Dict, Any, List, Optional

from core.database import db
from core.audit import record_audit
from core.module_registry import registry
from modules.iam.models import UserSession
from modules.academics.models import (
    StudentProfile, LecturerProfile, Enrollment,
    AttendanceRecord, TimetableSlot, CourseAllocation, Semester
)
from modules.finance.models import FeeLedger
from modules.exams.models import (
    SemesterResult, StudentMark, AssessmentComponent,
    VerificationRequest
)

logger = logging.getLogger("ai_bot.tools")

# Mapping of tool names to their authorized roles
TOOL_PERMISSIONS: Dict[str, List[str]] = {
    # STUDENT tools
    "get_my_attendance": ["STUDENT"],
    "get_my_timetable": ["STUDENT"],
    "get_my_fees_and_hall_ticket": ["STUDENT"],
    "get_my_results": ["STUDENT"],

    # LECTURER tools
    "get_my_allocated_courses": ["LECTURER"],
    "get_unlocked_marks_summary": ["LECTURER"],
    "get_my_low_attendance_students": ["LECTURER"],

    # ACADEMIC_OFFICE tools
    "get_pending_verifications_count": ["ACADEMIC_OFFICE"],
    "get_unpublished_results_summary": ["ACADEMIC_OFFICE"],

    # ID_ADMIN tools
    "get_active_sessions_count": ["ID_ADMIN"],
}


# ─────────────────────────────────────────────────────────────────────────────
# 1. Student Tools
# ─────────────────────────────────────────────────────────────────────────────

def get_my_attendance(user, role: str, scopes, args: dict) -> dict:
    """Returns overall and subject-wise attendance percentages for the authenticated student."""
    student = StudentProfile.query.filter_by(user_id=user.id).first()
    if not student:
        return {"error": "Student profile not found."}

    course_query = (args.get("course_query") or "").lower().strip()
    enrollments = Enrollment.query.filter_by(student_id=student.id, status="ENROLLED").all()

    subject_data = []
    total_sessions_all = 0
    attended_sessions_all = 0

    for e in enrollments:
        alloc = e.allocation
        course = alloc.course if alloc else None
        c_code = course.code if course else f"ALLOC-{e.allocation_id}"
        c_title = course.title if course else "Unknown Subject"

        records = AttendanceRecord.query.filter_by(
            allocation_id=e.allocation_id,
            student_id=student.id
        ).all()

        tot = len(records)
        pres = sum(1 for r in records if r.status in ("PRESENT", "EXCUSED"))
        pct = round((pres / tot) * 100.0, 1) if tot > 0 else 100.0
        is_defaulter = pct < 75.0

        total_sessions_all += tot
        attended_sessions_all += pres

        item = {
            "course_code": c_code,
            "course_title": c_title,
            "attended": pres,
            "total_sessions": tot,
            "percentage": pct,
            "defaulter": is_defaulter,
        }

        if not course_query or (course_query in c_code.lower() or course_query in c_title.lower()):
            item["matched"] = True
        else:
            item["matched"] = False

        subject_data.append(item)

    overall_pct = (
        round((attended_sessions_all / total_sessions_all) * 100.0, 1)
        if total_sessions_all > 0 else 100.0
    )

    return {
        "student_roll": student.roll_number,
        "overall_percentage": overall_pct,
        "overall_defaulter": overall_pct < 75.0,
        "subjects": subject_data,
        "total_courses": len(subject_data),
    }


def get_my_timetable(user, role: str, scopes, args: dict) -> dict:
    """Returns enrolled weekly timetable slots for the authenticated student."""
    student = StudentProfile.query.filter_by(user_id=user.id).first()
    if not student:
        return {"error": "Student profile not found."}

    day_filter = (args.get("day") or "").upper().strip()
    enrollments = Enrollment.query.filter_by(student_id=student.id, status="ENROLLED").all()
    alloc_ids = [e.allocation_id for e in enrollments]

    if not alloc_ids:
        return {"student_roll": student.roll_number, "timetable_slots": []}

    query = TimetableSlot.query.filter(TimetableSlot.allocation_id.in_(alloc_ids))
    if day_filter:
        query = query.filter(TimetableSlot.day_of_week == day_filter)

    slots = query.order_by(TimetableSlot.day_of_week, TimetableSlot.hour_slot).all()

    slot_list = []
    for s in slots:
        c_code = s.allocation.course.code if (s.allocation and s.allocation.course) else "N/A"
        c_title = s.allocation.course.title if (s.allocation and s.allocation.course) else "N/A"
        slot_list.append({
            "day": s.day_of_week,
            "hour_slot": s.hour_slot,
            "start_time": s.start_time.strftime("%H:%M") if s.start_time else None,
            "end_time": s.end_time.strftime("%H:%M") if s.end_time else None,
            "room": s.room,
            "course_code": c_code,
            "course_title": c_title,
        })

    return {
        "student_roll": student.roll_number,
        "total_slots": len(slot_list),
        "timetable_slots": slot_list,
    }


def get_my_fees_and_hall_ticket(user, role: str, scopes, args: dict) -> dict:
    """Returns fee status and hall ticket eligibility gate summary for the authenticated student."""
    student = StudentProfile.query.filter_by(user_id=user.id).first()
    if not student:
        return {"error": "Student profile not found."}

    ledgers = FeeLedger.query.filter_by(student_id=student.id).all()
    total_due = sum(l.amount_due for l in ledgers)
    total_paid = sum(l.amount_paid for l in ledgers)
    unpaid_balance = round(max(0.0, total_due - total_paid), 2)

    # Active semester fee clearance
    active_sem = Semester.query.filter_by(is_active=True).first()
    active_sem_unpaid = 0.0
    if active_sem:
        sem_ledgers = [l for l in ledgers if l.semester_id == active_sem.id]
        active_sem_unpaid = sum(max(0.0, l.amount_due - l.amount_paid) for l in sem_ledgers if l.status != "WAIVED")

    fees_cleared = (active_sem_unpaid <= 0.0)

    # Attendance clearance (>= 75% in all enrolled courses)
    enrollments = Enrollment.query.filter_by(student_id=student.id, status="ENROLLED").all()
    attendance_cleared = True
    defaulter_courses = []
    for e in enrollments:
        records = AttendanceRecord.query.filter_by(allocation_id=e.allocation_id, student_id=student.id).all()
        tot = len(records)
        pres = sum(1 for r in records if r.status in ("PRESENT", "EXCUSED"))
        pct = round((pres / tot) * 100.0, 1) if tot > 0 else 100.0
        if pct < 75.0:
            attendance_cleared = False
            course_name = e.allocation.course.code if (e.allocation and e.allocation.course) else f"Alloc-{e.allocation_id}"
            defaulter_courses.append(f"{course_name} ({pct}%)")

    hall_ticket_eligible = fees_cleared and attendance_cleared

    return {
        "student_roll": student.roll_number,
        "total_unpaid_balance": unpaid_balance,
        "active_semester_fees_cleared": fees_cleared,
        "attendance_cleared": attendance_cleared,
        "defaulter_courses": defaulter_courses,
        "hall_ticket_eligible": hall_ticket_eligible,
        "status_message": (
            "Eligible to download Hall Ticket"
            if hall_ticket_eligible
            else f"Blocked from Hall Ticket: {'Unpaid fees' if not fees_cleared else ''} {'Low attendance in: ' + ', '.join(defaulter_courses) if not attendance_cleared else ''}".strip()
        ),
    }


def get_my_results(user, role: str, scopes, args: dict) -> dict:
    """Returns published semester SGPA/CGPA and locked internal assessment marks."""
    student = StudentProfile.query.filter_by(user_id=user.id).first()
    if not student:
        return {"error": "Student profile not found."}

    results = (
        SemesterResult.query.filter_by(student_id=student.id, is_published=True)
        .all()
    )

    published_results = []
    for r in results:
        published_results.append({
            "semester_id": r.semester_id,
            "sgpa": r.sgpa,
            "cgpa": r.cgpa,
            "total_credits_earned": r.total_credits_earned,
            "result_status": r.result_status,
            "published_at": r.published_at.isoformat() if r.published_at else None,
        })

    locked_marks = (
        StudentMark.query.filter_by(student_id=student.id)
        .filter(StudentMark.state.in_(["LOCKED", "MODERATED", "PUBLISHED"]))
        .all()
    )
    marks_summary = []
    for m in locked_marks:
        c_title = m.component.title if m.component else "Assessment"
        marks_summary.append({
            "component_title": c_title,
            "raw_score": m.raw_score,
            "moderated_score": m.moderated_score,
            "state": m.state,
        })

    return {
        "student_roll": student.roll_number,
        "published_results": published_results,
        "locked_course_marks": marks_summary,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 2. Lecturer Tools
# ─────────────────────────────────────────────────────────────────────────────

def get_my_allocated_courses(user, role: str, scopes, args: dict) -> dict:
    """Returns courses and sections allocated to the authenticated lecturer."""
    allocations = CourseAllocation.query.filter_by(lecturer_id=user.id).all()
    res = []
    for a in allocations:
        res.append({
            "allocation_id": a.id,
            "course_code": a.course.code if a.course else "N/A",
            "course_title": a.course.title if a.course else "N/A",
            "section": a.section,
            "semester_code": a.semester.code if a.semester else "N/A",
        })
    return {"lecturer_id": user.id, "allocations_count": len(res), "allocations": res}


def get_unlocked_marks_summary(user, role: str, scopes, args: dict) -> dict:
    """Returns summary of allocated courses that still have draft/unlocked marks."""
    allocations = CourseAllocation.query.filter_by(lecturer_id=user.id).all()
    alloc_ids = [a.id for a in allocations]
    if not alloc_ids:
        return {"unlocked_count": 0, "unlocked_allocations": []}

    draft_marks = (
        StudentMark.query.join(AssessmentComponent)
        .filter(AssessmentComponent.allocation_id.in_(alloc_ids), StudentMark.state == "DRAFT")
        .all()
    )

    unlocked_summary = []
    for mark in draft_marks:
        comp = mark.component
        alloc = comp.allocation if comp else None
        c_code = alloc.course.code if (alloc and alloc.course) else "N/A"
        unlocked_summary.append({
            "allocation_id": alloc.id if alloc else None,
            "course_code": c_code,
            "component_title": comp.title if comp else "N/A",
            "student_id": mark.student_id,
            "state": mark.state,
        })

    return {
        "lecturer_id": user.id,
        "draft_marks_count": len(unlocked_summary),
        "draft_marks": unlocked_summary[:20],
    }


def get_my_low_attendance_students(user, role: str, scopes, args: dict) -> dict:
    """Returns students with attendance < 75% in the lecturer's allocated sections."""
    allocations = CourseAllocation.query.filter_by(lecturer_id=user.id).all()
    low_att_list = []

    for a in allocations:
        enrollments = Enrollment.query.filter_by(allocation_id=a.id, status="ENROLLED").all()
        for e in enrollments:
            records = AttendanceRecord.query.filter_by(allocation_id=a.id, student_id=e.student_id).all()
            tot = len(records)
            pres = sum(1 for r in records if r.status in ("PRESENT", "EXCUSED"))
            pct = round((pres / tot) * 100.0, 1) if tot > 0 else 100.0
            if pct < 75.0:
                low_att_list.append({
                    "student_roll": e.student.roll_number if e.student else "N/A",
                    "course_code": a.course.code if a.course else "N/A",
                    "section": a.section,
                    "attendance_pct": pct,
                    "attended": pres,
                    "total_sessions": tot,
                })

    return {
        "lecturer_id": user.id,
        "defaulters_count": len(low_att_list),
        "defaulters": low_att_list,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 3. Academic Office Tools
# ─────────────────────────────────────────────────────────────────────────────

def get_pending_verifications_count(user, role: str, scopes, args: dict) -> dict:
    """Returns count of pending external degree verification requests."""
    count = VerificationRequest.query.filter_by(status="PENDING").count()
    return {"pending_verifications_count": count}


def get_unpublished_results_summary(user, role: str, scopes, args: dict) -> dict:
    """Returns count of course marks locked and ready for official result publication."""
    locked_count = StudentMark.query.filter(StudentMark.state.in_(["LOCKED", "MODERATED"])).count()
    active_sem = Semester.query.filter_by(is_active=True).first()
    return {
        "active_semester": active_sem.code if active_sem else None,
        "locked_course_marks_count": locked_count,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 4. ID Admin Tools
# ─────────────────────────────────────────────────────────────────────────────

def get_active_sessions_count(user, role: str, scopes, args: dict) -> dict:
    """Returns count of active server-side sessions and system health module statuses."""
    now = datetime.utcnow()
    active_count = UserSession.query.filter(
        UserSession.revoked == False,
        UserSession.expires_at > now
    ).count()

    module_statuses = registry.all_statuses()
    return {
        "active_sessions_count": active_count,
        "module_statuses": module_statuses,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Tool Dispatcher with Strict RBAC/ABAC Enforcement
# ─────────────────────────────────────────────────────────────────────────────

TOOL_FUNCTIONS = {
    "get_my_attendance": get_my_attendance,
    "get_my_timetable": get_my_timetable,
    "get_my_fees_and_hall_ticket": get_my_fees_and_hall_ticket,
    "get_my_results": get_my_results,
    "get_my_allocated_courses": get_my_allocated_courses,
    "get_unlocked_marks_summary": get_unlocked_marks_summary,
    "get_my_low_attendance_students": get_my_low_attendance_students,
    "get_pending_verifications_count": get_pending_verifications_count,
    "get_unpublished_results_summary": get_unpublished_results_summary,
    "get_active_sessions_count": get_active_sessions_count,
}


def execute_tool(tool_name: str, user, role: str, scopes, args: dict) -> dict:
    """
    Executes a read-only live data tool.
    Strictly enforces role authorization; logs security audit event on violation.
    """
    if tool_name not in TOOL_PERMISSIONS or tool_name not in TOOL_FUNCTIONS:
        raise ValueError(f"Unknown data tool: '{tool_name}'")

    allowed_roles = TOOL_PERMISSIONS[tool_name]
    r_clean = (role or "").upper().strip()

    if r_clean not in allowed_roles:
        logger.warning(
            "[ai_bot.tools] Security Violation: User %s (Role %s) attempted restricted tool %s",
            getattr(user, "id", None), r_clean, tool_name
        )
        record_audit(
            action_type="AI_UNAUTHORIZED_TOOL_ATTEMPT",
            target_entity="AI_TOOL",
            target_entity_id=tool_name,
            reason=f"Role '{r_clean}' unauthorized for tool '{tool_name}'. Allowed: {allowed_roles}",
        )
        db.session.commit()
        raise PermissionError(f"Access denied: Role '{r_clean}' is not permitted to execute tool '{tool_name}'.")

    func = TOOL_FUNCTIONS[tool_name]
    return func(user, r_clean, scopes, args)
