"""
backend/modules/ai_bot/route_registry.py
Authoritative centralized manifest of all valid MAIS frontend routes tagged with allowed_roles.
"""
from typing import Dict, List, Any

ROUTE_MANIFEST: Dict[str, Dict[str, Any]] = {
    # ── STUDENT ROUTES ────────────────────────────────────────────────────────
    "student_dashboard": {
        "route_id": "student_dashboard",
        "path": "/student/dashboard",
        "label": "Student Dashboard",
        "allowed_roles": ["STUDENT"],
        "description": "Today's and weekly timetable slots, attendance %, recent notices, and academic overview.",
    },
    "student_academics": {
        "route_id": "student_academics",
        "path": "/student/academics",
        "label": "Academics & Courses",
        "allowed_roles": ["STUDENT"],
        "description": "Enrolled courses, course syllabi, faculty contacts, and elective add/drop enrollment.",
    },
    "student_exams": {
        "route_id": "student_exams",
        "path": "/student/exams",
        "label": "Examinations & Results",
        "allowed_roles": ["STUDENT"],
        "description": "Exam schedules, hall ticket download, internal assessment marks, results, and unofficial grade transcripts.",
    },
    "student_fees": {
        "route_id": "student_fees",
        "path": "/student/fees",
        "label": "Fees & Requests",
        "allowed_roles": ["STUDENT"],
        "description": "Itemized semester fee breakdown, online fee payment simulation, receipts, and bonafide/revaluation/duplicate ID requests.",
    },

    # ── LECTURER ROUTES ───────────────────────────────────────────────────────
    "lecturer_courses": {
        "route_id": "lecturer_courses",
        "path": "/lecturer/courses",
        "label": "My Allocated Courses",
        "allowed_roles": ["LECTURER"],
        "description": "Allocated subjects and sections, teaching schedule, student rosters, and syllabus upload.",
    },
    "lecturer_attendance": {
        "route_id": "lecturer_attendance",
        "path": "/lecturer/attendance",
        "label": "Attendance Marking",
        "allowed_roles": ["LECTURER"],
        "description": "Hour-wise attendance marking, session locking, bulk status toggles, and attendance defaulter list (<75%).",
    },
    "lecturer_assessments": {
        "route_id": "lecturer_assessments",
        "label": "Internal Assessments",
        "path": "/lecturer/assessments",
        "allowed_roles": ["LECTURER"],
        "description": "Configure assessment components (100% weight validation) and draft-to-final-lock internal marks entry.",
    },
    "lecturer_advising": {
        "route_id": "lecturer_advising",
        "path": "/lecturer/advising",
        "label": "Student Advising",
        "allowed_roles": ["LECTURER"],
        "description": "Assigned mentees overview, academic advisement records, and student leave request approvals.",
    },
    "lecturer_scheduler": {
        "route_id": "lecturer_scheduler",
        "path": "/lecturer/scheduler",
        "label": "Class Scheduler",
        "allowed_roles": ["LECTURER"],
        "description": "Visual room-occupancy matrix, free timing suggestions, and conflict-safe class slot booking.",
    },

    # ── ACADEMIC OFFICE ROUTES ────────────────────────────────────────────────
    "ao_programs": {
        "route_id": "ao_programs",
        "path": "/academic-office/programs",
        "label": "Programs & Structure",
        "allowed_roles": ["ACADEMIC_OFFICE"],
        "description": "Schools, departments, UG/PG degree programs, course catalogue, and semester rollover.",
    },
    "ao_enrollment": {
        "route_id": "ao_enrollment",
        "path": "/academic-office/enrollment",
        "label": "Enrollment & Timetables",
        "allowed_roles": ["ACADEMIC_OFFICE"],
        "description": "Student admissions, lecturer course allocations, elective registration windows, and master timetable conflict checker.",
    },
    "ao_scheduler": {
        "route_id": "ao_scheduler",
        "path": "/academic-office/scheduler",
        "label": "Campus Class Scheduler",
        "allowed_roles": ["ACADEMIC_OFFICE"],
        "description": "Institution-wide visual room-occupancy scheduler, 50-room clash detector, and automatic room recommender.",
    },
    "ao_exam_control": {
        "route_id": "ao_exam_control",
        "path": "/academic-office/exam-control",
        "label": "Exam Control & Results",
        "allowed_roles": ["ACADEMIC_OFFICE"],
        "description": "Examination timetable scheduling, mark unlock exceptions, statistical moderation, official results publication, and transcripts.",
    },
    "ao_verification": {
        "route_id": "ao_verification",
        "path": "/academic-office/verification",
        "label": "Direct Verification & Reports",
        "allowed_roles": ["ACADEMIC_OFFICE"],
        "description": "External employer direct degree verification request queue and regulatory CSV export generator.",
    },

    # ── CALENDAR ROUTES ───────────────────────────────────────────────────────
    "student_calendar": {
        "route_id": "student_calendar",
        "path": "/student/calendar",
        "label": "My Student Calendar",
        "allowed_roles": ["STUDENT"],
        "description": "Personalized student weekly timetable and exam schedule scoped strictly to enrolled courses.",
    },
    "lecturer_calendar": {
        "route_id": "lecturer_calendar",
        "path": "/lecturer/calendar",
        "label": "My Teaching Calendar",
        "allowed_roles": ["LECTURER"],
        "description": "Personalized lecturer weekly timetable and exam schedule scoped strictly to allocated teaching courses.",
    },
    "school_calendar": {
        "route_id": "school_calendar",
        "path": "/directory/calendar",
        "label": "School Calendar",
        "allowed_roles": ["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"],
        "description": "Public Campus Directory school-wide hierarchical timetable calendar (Semester > Month > Week) with multi-course picker and .ics export.",
    },

    # ── ID ADMIN ROUTES ───────────────────────────────────────────────────────
    "admin_users": {
        "route_id": "admin_users",
        "path": "/admin/users",
        "label": "User Directory & Provisioning",
        "allowed_roles": ["ID_ADMIN"],
        "description": "User accounts directory, bulk student onboarding, account lock/unlock, password resets, and MFA management.",
    },
    "admin_roles": {
        "route_id": "admin_roles",
        "path": "/admin/roles",
        "label": "Role & ABAC Scopes",
        "allowed_roles": ["ID_ADMIN"],
        "description": "Dual-layer RBAC system roles and time-bounded ABAC attribute scope assignments.",
    },
    "admin_audit": {
        "route_id": "admin_audit",
        "path": "/admin/audit",
        "label": "Sessions & Audit Trail",
        "allowed_roles": ["ID_ADMIN"],
        "description": "Live active sessions view, forced session revocation, and SHA-256 hash-chained tamper-evident audit logs.",
    },
    "admin_health": {
        "route_id": "admin_health",
        "path": "/admin/health",
        "label": "System Health & Settings",
        "allowed_roles": ["ID_ADMIN"],
        "description": "Component health diagnostics, fault-isolation module maintenance mode toggles, SQLite WAL backups, and system settings.",
    },
}


def get_permitted_routes(role: str) -> List[Dict[str, Any]]:
    """Returns all route descriptors permitted for the specified user role."""
    r_clean = (role or "").upper().strip()
    permitted = []
    for route_id, info in ROUTE_MANIFEST.items():
        if r_clean in info["allowed_roles"]:
            permitted.append({
                "route_id": info["route_id"],
                "path": info["path"],
                "label": info["label"],
                "description": info["description"],
            })
    return permitted


def get_fallback_route(role: str) -> Dict[str, Any]:
    """Returns the primary landing route descriptor for the user role."""
    r_clean = (role or "").upper().strip()
    if r_clean == "STUDENT":
        return ROUTE_MANIFEST["student_dashboard"]
    elif r_clean == "LECTURER":
        return ROUTE_MANIFEST["lecturer_courses"]
    elif r_clean == "ACADEMIC_OFFICE":
        return ROUTE_MANIFEST["ao_programs"]
    elif r_clean == "ID_ADMIN":
        return ROUTE_MANIFEST["admin_users"]
    return {"route_id": "home", "path": "/", "label": "Home", "allowed_roles": []}
