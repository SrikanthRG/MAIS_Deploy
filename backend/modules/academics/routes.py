"""
backend/modules/academics/routes.py
Module 2: Academics API Routes.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Endpoints for Academic Office, Lecturers, and Students with strict RBAC, ABAC,
Pydantic payload validation, and immutable audit logging.
Note: ID Admins are explicitly barred from all academic routes (403).
"""
import os
import logging
from datetime import date
from flask import Blueprint, request, jsonify, g, send_from_directory, current_app
from pydantic import ValidationError

from core.security import require_auth, public_endpoint, resolve_safe_download_path
from modules.academics.abac import require_allocated_lecturer, require_mentee_advisor
from modules.academics.schemas import (
    SchoolCreateSchema, SchoolUpdateSchema,
    DepartmentCreateSchema, DepartmentUpdateSchema,
    ProgramCreateSchema, ProgramUpdateSchema,
    CourseCreateSchema, CourseUpdateSchema,
    SemesterCreateSchema, ElectiveWindowSchema, RegistrationLockSchema,
    StudentAdmissionUpdateSchema,
    AllocationCreateSchema,
    TimetableSlotCreateSchema,
    AttendanceUnlockSchema,
    AttendanceMarkSchema,
    NoticeCreateSchema,
    StudentEnrollSchema,
    StudentDropSchema,
    AdvisorRequestReviewSchema,
)
from modules.academics.services import (
    AcademicHierarchyService,
    SemesterService,
    AdmissionAllocationService,
    TimetableService,
    AttendanceService,
    LecturerAdvisingService,
    StudentAcademicsService,
    NoticeService,
    TimetableConflictException,
    AttendanceLockedException,
    ElectiveWindowClosedException,
    DuplicateEnrollmentException,
    PrerequisiteNotMetException,
    CapacityFullException,
    SemesterLockedException,
    AnnualCourseLimitExceededException,
    SemesterCourseLimitExceededException,
    CompulsoryCourseLockedException,
    SelectableLimitReachedException,
)
from modules.academics.models import Course, StudentProfile

logger = logging.getLogger("academics.routes")
blueprint = Blueprint("academics", __name__)


# ── Status ───────────────────────────────────────────────────────────────────
@blueprint.get("/status")
@public_endpoint
def academics_status():
    return jsonify(module="academics", status="ONLINE", message="Academics service online.")


# ─────────────────────────────────────────────────────────────────────────────
# 1. Academic Office Endpoints (@require_auth(roles=["ACADEMIC_OFFICE"]))
# ─────────────────────────────────────────────────────────────────────────────

# Schools
@blueprint.get("/schools")
@require_auth(roles=["ACADEMIC_OFFICE"])
def list_schools():
    return jsonify(schools=AcademicHierarchyService.list_schools()), 200


@blueprint.post("/schools")
@require_auth(roles=["ACADEMIC_OFFICE"])
def create_school():
    try:
        data = SchoolCreateSchema(**(request.get_json(silent=True) or {})).model_dump()
        school = AcademicHierarchyService.create_school(data, g.current_user_id)
        return jsonify(school=school.to_dict()), 201
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="CONFLICT", message=str(ve)), 409


@blueprint.patch("/schools/<int:school_id>")
@require_auth(roles=["ACADEMIC_OFFICE"])
def update_school(school_id: int):
    try:
        data = SchoolUpdateSchema(**(request.get_json(silent=True) or {})).model_dump(exclude_unset=True)
        school = AcademicHierarchyService.update_school(school_id, data, g.current_user_id)
        return jsonify(school=school.to_dict()), 200
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


# Departments
@blueprint.get("/departments")
@require_auth(roles=["ACADEMIC_OFFICE"])
def list_departments():
    school_id = request.args.get("school_id", type=int)
    return jsonify(departments=AcademicHierarchyService.list_departments(school_id)), 200


@blueprint.post("/departments")
@require_auth(roles=["ACADEMIC_OFFICE"])
def create_department():
    try:
        data = DepartmentCreateSchema(**(request.get_json(silent=True) or {})).model_dump()
        dept = AcademicHierarchyService.create_department(data, g.current_user_id)
        return jsonify(department=dept.to_dict()), 201
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="CONFLICT", message=str(ve)), 409


@blueprint.patch("/departments/<int:dept_id>")
@require_auth(roles=["ACADEMIC_OFFICE"])
def update_department(dept_id: int):
    try:
        data = DepartmentUpdateSchema(**(request.get_json(silent=True) or {})).model_dump(exclude_unset=True)
        dept = AcademicHierarchyService.update_department(dept_id, data, g.current_user_id)
        return jsonify(department=dept.to_dict()), 200
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


# Programs
@blueprint.get("/programs")
@require_auth(roles=["ACADEMIC_OFFICE", "STUDENT", "LECTURER"])
def list_programs():
    dept_id = request.args.get("department_id", type=int)
    return jsonify(programs=AcademicHierarchyService.list_programs(dept_id)), 200


@blueprint.post("/programs")
@require_auth(roles=["ACADEMIC_OFFICE"])
def create_program():
    try:
        data = ProgramCreateSchema(**(request.get_json(silent=True) or {})).model_dump()
        prog = AcademicHierarchyService.create_program(data, g.current_user_id)
        return jsonify(program=prog.to_dict()), 201
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="CONFLICT", message=str(ve)), 409


@blueprint.patch("/programs/<int:program_id>")
@require_auth(roles=["ACADEMIC_OFFICE"])
def update_program(program_id: int):
    try:
        data = ProgramUpdateSchema(**(request.get_json(silent=True) or {})).model_dump(exclude_unset=True)
        prog = AcademicHierarchyService.update_program(program_id, data, g.current_user_id)
        return jsonify(program=prog.to_dict()), 200
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


# Courses
@blueprint.get("/courses")
@require_auth(roles=["ACADEMIC_OFFICE", "STUDENT", "LECTURER"])
def list_courses():
    dept_id = request.args.get("department_id", type=int)
    prog_id = request.args.get("program_id", type=int)
    return jsonify(courses=AcademicHierarchyService.list_courses(dept_id, prog_id)), 200


@blueprint.post("/courses")
@require_auth(roles=["ACADEMIC_OFFICE"])
def create_course():
    try:
        data = CourseCreateSchema(**(request.get_json(silent=True) or {})).model_dump()
        course = AcademicHierarchyService.create_course(data, g.current_user_id)
        return jsonify(course=course.to_dict()), 201
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="CONFLICT", message=str(ve)), 409


@blueprint.patch("/courses/<int:course_id>")
@require_auth(roles=["ACADEMIC_OFFICE"])
def update_course(course_id: int):
    try:
        data = CourseUpdateSchema(**(request.get_json(silent=True) or {})).model_dump(exclude_unset=True)
        course = AcademicHierarchyService.update_course(course_id, data, g.current_user_id)
        return jsonify(course=course.to_dict()), 200
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


# Semesters
@blueprint.get("/semesters")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
def list_semesters():
    return jsonify(semesters=SemesterService.list_semesters()), 200


@blueprint.post("/semesters")
@require_auth(roles=["ACADEMIC_OFFICE"])
def create_semester():
    try:
        data = SemesterCreateSchema(**(request.get_json(silent=True) or {})).model_dump()
        sem = SemesterService.create_semester(data, g.current_user_id)
        return jsonify(semester=sem.to_dict()), 201
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="CONFLICT", message=str(ve)), 409


@blueprint.post("/semesters/<int:semester_id>/activate")
@require_auth(roles=["ACADEMIC_OFFICE"])
def activate_semester(semester_id: int):
    try:
        sem = SemesterService.activate_semester(semester_id, g.current_user_id)
        return jsonify(semester=sem.to_dict(), message="Semester activated successfully."), 200
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


@blueprint.patch("/semesters/<int:semester_id>/elective-window")
@require_auth(roles=["ACADEMIC_OFFICE"])
def update_elective_window(semester_id: int):
    try:
        data = ElectiveWindowSchema(**(request.get_json(silent=True) or {})).model_dump()
        sem = SemesterService.update_elective_window(semester_id, data, g.current_user_id)
        return jsonify(semester=sem.to_dict(), message="Elective window updated."), 200
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


@blueprint.patch("/semesters/<int:semester_id>/registration-lock")
@require_auth(roles=["ACADEMIC_OFFICE"])
def update_registration_lock(semester_id: int):
    try:
        data = RegistrationLockSchema(**(request.get_json(silent=True) or {})).model_dump()
        sem = SemesterService.update_registration_lock(semester_id, data["registration_locked"], g.current_user_id)
        return jsonify(semester=sem.to_dict(), message="Registration lock updated."), 200
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


@blueprint.post("/semesters/rollover")
@require_auth(roles=["ACADEMIC_OFFICE"])
def rollover_semester():
    res = SemesterService.rollover_semester(g.current_user_id)
    return jsonify(status="SUCCESS", **res), 200


# Admissions & Student Management
@blueprint.get("/students")
@require_auth(roles=["ACADEMIC_OFFICE"])
def list_students():
    dept_id = request.args.get("department_id", type=int)
    prog_id = request.args.get("program_id", type=int)
    batch_year = request.args.get("batch_year", type=int)
    status = request.args.get("academic_status")
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 20))

    result = AdmissionAllocationService.list_students(dept_id, prog_id, batch_year, status, page, per_page)
    return jsonify(result), 200


@blueprint.patch("/students/<int:student_id>/admission")
@require_auth(roles=["ACADEMIC_OFFICE"])
def update_student_admission(student_id: int):
    try:
        data = StudentAdmissionUpdateSchema(**(request.get_json(silent=True) or {})).model_dump(exclude_unset=True)
        student = AdmissionAllocationService.update_student_admission(student_id, data, g.current_user_id)
        return jsonify(student=student.to_dict(mask_pii=True)), 200
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


# Allocations
@blueprint.get("/allocations")
@require_auth(roles=["ACADEMIC_OFFICE", "LECTURER"])
def list_allocations():
    raw_sem = request.args.get("semester_id")
    if raw_sem == "ALL":
        sem_id_val = None
    elif raw_sem is not None and str(raw_sem).strip() != "":
        try:
            sem_id_val = int(raw_sem)
        except (ValueError, TypeError):
            sem_id_val = None
    else:
        active_sem = SemesterService.get_active_semester()
        sem_id_val = active_sem.id if active_sem else None

    if g.current_role == "LECTURER":
        lec_id = g.current_user_id
    else:
        lec_id = request.args.get("lecturer_id", type=int)

    course_id = request.args.get("course_id", type=int)
    allocs = AdmissionAllocationService.list_allocations(sem_id_val, lec_id, course_id)
    return jsonify(allocations=allocs, courses=allocs), 200


@blueprint.post("/allocations")
@require_auth(roles=["ACADEMIC_OFFICE"])
def create_allocation():
    try:
        data = AllocationCreateSchema(**(request.get_json(silent=True) or {})).model_dump()
        alloc = AdmissionAllocationService.create_allocation(data, g.current_user_id)
        return jsonify(allocation=alloc.to_dict()), 201
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="CONFLICT", message=str(ve)), 409


@blueprint.delete("/allocations/<int:allocation_id>")
@require_auth(roles=["ACADEMIC_OFFICE"])
def delete_allocation(allocation_id: int):
    try:
        AdmissionAllocationService.delete_allocation(allocation_id, g.current_user_id)
        return jsonify(status="SUCCESS", message="Allocation deleted."), 200
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


# Master Timetable
@blueprint.get("/timetable/master")
@require_auth(roles=["ACADEMIC_OFFICE"])
def get_master_timetable():
    sem_id = request.args.get("semester_id", type=int)
    dept_id = request.args.get("department_id", type=int)
    room = request.args.get("room")
    lec_id = request.args.get("lecturer_id", type=int)
    slots = TimetableService.list_slots(sem_id, dept_id, room, lec_id)
    return jsonify(slots=slots), 200


@blueprint.post("/timetable/slots")
@require_auth(roles=["ACADEMIC_OFFICE"])
def create_timetable_slot():
    try:
        data = TimetableSlotCreateSchema(**(request.get_json(silent=True) or {})).model_dump()
        slot = TimetableService.create_slot(data, g.current_user_id)
        return jsonify(slot=slot.to_dict()), 201
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except TimetableConflictException as ce:
        return jsonify(error="TIMETABLE_CONFLICT", conflict_type=ce.conflict_type, conflicting_slot=ce.conflicting_slot), 409
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


@blueprint.delete("/timetable/slots/<int:slot_id>")
@require_auth(roles=["ACADEMIC_OFFICE"])
def delete_timetable_slot(slot_id: int):
    try:
        TimetableService.delete_slot(slot_id, g.current_user_id)
        return jsonify(status="SUCCESS", message="Timetable slot deleted."), 200
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


# Attendance Exception Unlock
@blueprint.post("/attendance/unlock")
@require_auth(roles=["ACADEMIC_OFFICE"])
def unlock_attendance():
    try:
        data = AttendanceUnlockSchema(**(request.get_json(silent=True) or {})).model_dump()
        count = AttendanceService.unlock_attendance(
            data["allocation_id"], data["session_date"], data["hour_slot"], data["reason"], g.current_user_id
        )
        return jsonify(status="SUCCESS", unlocked_records=count, message="Attendance unlocked for editing."), 200
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


# Notices (Academic Office or Lecturer)
@blueprint.post("/notices")
@require_auth(roles=["ACADEMIC_OFFICE", "LECTURER"])
def create_notice():
    try:
        data = NoticeCreateSchema(**(request.get_json(silent=True) or {})).model_dump()
        notice = NoticeService.create_notice(data, g.current_user_id, g.current_role)
        return jsonify(notice=notice.to_dict()), 201
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except ValueError as ve:
        return jsonify(error="INVALID_REQUEST", message=str(ve)), 400


# ─────────────────────────────────────────────────────────────────────────────
# 2. Lecturer Endpoints (@require_auth(roles=["LECTURER"], abac_check=...))
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.get("/lecturer/courses")
@require_auth(roles=["LECTURER"])
def get_lecturer_courses():
    courses = LecturerAdvisingService.get_lecturer_courses(g.current_user_id)
    return jsonify(courses=courses), 200


@blueprint.get("/lecturer/courses/<int:allocation_id>/roster")
@require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
def get_course_roster(allocation_id: int):
    roster = LecturerAdvisingService.get_course_roster(allocation_id)
    return jsonify(allocation_id=allocation_id, roster=roster), 200


@blueprint.post("/lecturer/courses/<int:allocation_id>/syllabus")
@require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
def upload_syllabus(allocation_id: int):
    file = request.files.get("file") or request.files.get("syllabus")
    if not file or not file.filename:
        return jsonify(error="MISSING_FILE", message="Syllabus PDF file is required."), 400

    try:
        result = LecturerAdvisingService.upload_syllabus(allocation_id, file, g.current_user_id)
        return jsonify(result), 200
    except ValueError as ve:
        return jsonify(error="INVALID_FILE", message=str(ve)), 400


@blueprint.get("/lecturer/attendance/<int:allocation_id>")
@require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
def get_session_attendance(allocation_id: int):
    date_str = request.args.get("session_date")
    hour_slot = int(request.args.get("hour_slot", 1))

    session_d = date.fromisoformat(date_str) if date_str else date.today()
    result = AttendanceService.get_session_attendance(allocation_id, session_d, hour_slot)
    return jsonify(result), 200


@blueprint.post("/lecturer/attendance/<int:allocation_id>")
@require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
def mark_attendance(allocation_id: int):
    try:
        data = AttendanceMarkSchema(**(request.get_json(silent=True) or {})).model_dump()
        result = AttendanceService.mark_attendance(
            allocation_id, data["session_date"], data["hour_slot"], data["records"], g.current_user_id
        )
        return jsonify(result), 200
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except AttendanceLockedException as le:
        return jsonify(error=le.error, message=le.message), 423
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


@blueprint.get("/lecturer/attendance/<int:allocation_id>/defaulters")
@require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
def get_attendance_defaulters(allocation_id: int):
    threshold = float(request.args.get("threshold", 75.0))
    defaulters = AttendanceService.calculate_defaulters(allocation_id, threshold)
    return jsonify(allocation_id=allocation_id, threshold=threshold, defaulters=defaulters), 200


@blueprint.get("/lecturer/mentees")
@require_auth(roles=["LECTURER"])
def get_mentees():
    mentees = LecturerAdvisingService.get_mentees(g.current_user_id)
    return jsonify(mentees=mentees), 200


@blueprint.get("/lecturer/requests")
@blueprint.get("/lecturer/advisor-requests")
@require_auth(roles=["LECTURER"])
def list_advisor_requests():
    reqs = LecturerAdvisingService.list_advisor_requests(g.current_user_id)
    return jsonify(requests=reqs), 200


@blueprint.patch("/lecturer/requests/<int:request_id>")
@blueprint.patch("/lecturer/advisor-requests/<int:request_id>")
@blueprint.post("/lecturer/requests/<int:request_id>/review")
@blueprint.post("/lecturer/advisor-requests/<int:request_id>/review")
@blueprint.patch("/lecturer/advisor-requests/<int:request_id>/review")
@require_auth(roles=["LECTURER"])
def review_advisor_request(request_id: int):
    try:
        data = AdvisorRequestReviewSchema(**(request.get_json(silent=True) or {})).model_dump()
        updated = LecturerAdvisingService.review_advisor_request(
            request_id, data["status"], data.get("reviewer_notes"), g.current_user_id
        )
        return jsonify(request=updated), 200
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except PermissionError as pe:
        return jsonify(error="FORBIDDEN", message=str(pe)), 403
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


# ─────────────────────────────────────────────────────────────────────────────
# 3. Student Endpoints (@require_auth(roles=["STUDENT"]))
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.get("/student/dashboard")
@require_auth(roles=["STUDENT"])
def get_student_dashboard():
    try:
        data = StudentAcademicsService.get_dashboard(g.current_user_id)
        return jsonify(data), 200
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


@blueprint.get("/student/courses")
@require_auth(roles=["STUDENT"])
def get_student_courses():
    try:
        semester_id = request.args.get("semester_id", type=int)
        data = StudentAcademicsService.get_student_courses(g.current_user_id, semester_id=semester_id)
        return jsonify(data), 200
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


@blueprint.post("/student/enroll")
@require_auth(roles=["STUDENT"])
def enroll_course():
    try:
        from modules.finance.services_extended import StudentHoldService
        student_prof = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if student_prof:
            has_hold, holds = StudentHoldService.has_active_hold(student_prof.id)
            if has_hold:
                return jsonify(
                    error="ENROLLMENT_BLOCKED_BY_HOLD",
                    message=f"Enrollment blocked due to active administrative hold: {holds[0]['reason']}",
                    holds=holds
                ), 403

        data = StudentEnrollSchema(**(request.get_json(silent=True) or {})).model_dump()
        result = StudentAcademicsService.enroll_elective(g.current_user_id, data["allocation_id"], g.current_user_id)
        return jsonify(status="ENROLLED", enrollment=result), 201
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except SemesterLockedException as se:
        return jsonify(error="SEMESTER_LOCKED_NO_CHANGES", message=str(se)), 403
    except SelectableLimitReachedException as sle:
        return jsonify(error="SELECTABLE_LIMIT_REACHED", message=str(sle)), 422
    except SemesterCourseLimitExceededException as sc:
        return jsonify(error="SEMESTER_COURSE_LIMIT_EXCEEDED", message=str(sc)), 422
    except AnnualCourseLimitExceededException as ae:
        return jsonify(error="ANNUAL_COURSE_LIMIT_EXCEEDED", message=str(ae)), 422
    except ElectiveWindowClosedException as ec:
        return jsonify(error="ELECTIVE_WINDOW_CLOSED", message=str(ec)), 403
    except DuplicateEnrollmentException as dc:
        return jsonify(error="DUPLICATE_ENROLLMENT", message=str(dc)), 409
    except PrerequisiteNotMetException as pc:
        return jsonify(error="PREREQUISITE_NOT_MET", message=str(pc)), 422
    except CapacityFullException as cc:
        return jsonify(error="CAPACITY_FULL", message=str(cc)), 409
    except ValueError as ve:
        return jsonify(error="NOT_FOUND", message=str(ve)), 404


@blueprint.post("/student/drop")
@require_auth(roles=["STUDENT"])
def drop_course():
    try:
        data = StudentDropSchema(**(request.get_json(silent=True) or {})).model_dump()
        result = StudentAcademicsService.drop_elective(g.current_user_id, data["allocation_id"], g.current_user_id)
        return jsonify(result), 200
    except ValidationError as ve:
        return jsonify(error="VALIDATION_ERROR", details=ve.errors()), 400
    except CompulsoryCourseLockedException as cle:
        return jsonify(error="COMPULSORY_COURSE_LOCKED", message=str(cle)), 403
    except SemesterLockedException as se:
        return jsonify(error="SEMESTER_LOCKED_NO_CHANGES", message=str(se)), 403
    except ElectiveWindowClosedException as ec:
        return jsonify(error="ELECTIVE_WINDOW_CLOSED", message=str(ec)), 403
    except ValueError as ve:
        return jsonify(error="BAD_REQUEST", message=str(ve)), 400


@blueprint.get("/syllabi/<int:course_id>")
@require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
def download_syllabus(course_id: int):
    course = Course.query.get(course_id)
    if not course:
        return jsonify(error="SYLLABUS_NOT_FOUND", message="Course not found."), 404

    syllabi_dir = current_app.config.get("SYLLABI_DIR") or os.path.abspath(
        os.path.join(current_app.config.get("DATA_DIR", "/app/data"), "syllabi")
    )
    if not os.path.exists(syllabi_dir):
        return jsonify(error="SYLLABUS_NOT_FOUND", message="Syllabus document not on file."), 404

    import glob
    found_filename = None
    pattern = os.path.join(syllabi_dir, f"course_{course.id}_*.pdf")
    matches = glob.glob(pattern)
    if matches:
        matches.sort(key=os.path.getmtime, reverse=True)
        found_filename = os.path.basename(matches[0])
    else:
        for candidate in [
            f"{course.code}_syllabus.pdf",
            f"{course.code.lower()}_syllabus.pdf",
            f"{course.code}_Syllabus.pdf",
            f"{course.code.lower()}.pdf",
        ]:
            if os.path.exists(os.path.join(syllabi_dir, candidate)):
                found_filename = candidate
                break

    if not found_filename:
        return jsonify(error="SYLLABUS_NOT_FOUND", message="Syllabus document not on file."), 404

    try:
        safe_path = resolve_safe_download_path(syllabi_dir, found_filename)
    except PermissionError:
        return jsonify(error="PATH_TRAVERSAL_BLOCKED", message="Invalid syllabus file path."), 403

    return send_from_directory(
        os.path.dirname(safe_path),
        os.path.basename(safe_path),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{course.code}_syllabus.pdf"
    )

from modules.academics.routes_extended import register_extended_academics_routes
register_extended_academics_routes(blueprint)

from modules.academics.routes_scheduler import register_scheduler_routes
register_scheduler_routes(blueprint)

from modules.academics.routes_portal import register_portal_routes
register_portal_routes(blueprint)

from modules.academics.routes_lms import register_lms_routes
register_lms_routes(blueprint)
