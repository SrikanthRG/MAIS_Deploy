"""
backend/modules/exams/routes.py
Flask Blueprint for Module 3: Examinations.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Lecturer Assessment Components & Mark Entry (Draft -> Lock)
• Academic Office Exam Schedules, Moderation, Unlock Exceptions, Results Publication
• Student Exam Overview, Gated Hall Tickets, and Unofficial Transcripts
• Public External Accreditation & Direct Verification Lookup
"""
from io import BytesIO
from flask import Blueprint, request, jsonify, g, send_file
from pydantic import ValidationError

from core.limiter import limiter
from core.security import require_auth, public_endpoint
from core.audit import record_audit
from modules.academics.models import Semester, StudentProfile
from modules.exams.abac import require_allocated_lecturer
from modules.exams.schemas import (
    AssessmentComponentCreateSchema, AssessmentComponentUpdateSchema,
    MarksDraftBulkSchema, ExamScheduleCreateSchema,
    MarksUnlockSchema, MarksModerateSchema, ResultsPublishSchema,
    VerificationRequestPublicSchema, VerificationProcessSchema
)
from modules.exams.services import (
    ExamAssessmentService, ExamScheduleService, ExamModerationService,
    ExamResultService, ExamVerificationService, StudentExamService
)
from modules.exams.pdf_generator import (
    generate_hall_ticket_pdf, generate_transcript_pdf
)

blueprint = Blueprint("exams", __name__)


# ── Explicit ID Admin Barred Guard ──────────────────────────────────────────
@blueprint.before_request
def bar_id_admin_from_mutations():
    """Explicitly bars ID_ADMIN from mutating any marks, schedules, or results."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if hasattr(g, "current_role") and g.current_role == "ID_ADMIN":
            return jsonify(
                error="UNAUTHORIZED_ROLE_ACCESS",
                message="ID Admins are barred from modifying examination marks, schedules, or results."
            ), 403


# ─────────────────────────────────────────────────────────────────────────────
# 1. Lecturer Endpoints — Tab 3: Assessments
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.get("/lecturer/allocations/<int:allocation_id>/components")
@require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
def get_allocation_components(allocation_id: int):
    try:
        data = ExamAssessmentService.get_components_for_allocation(allocation_id)
        return jsonify(data), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404


@blueprint.post("/lecturer/allocations/<int:allocation_id>/components")
@require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
def save_allocation_components(allocation_id: int):
    payload = request.get_json(silent=True) or {}
    # Accept either {"components": [...]} or single component schema
    components_list = []
    if "components" in payload and isinstance(payload["components"], list):
        components_list = payload["components"]
    else:
        try:
            valid_comp = AssessmentComponentCreateSchema.model_validate(payload)
            components_list = [valid_comp.model_dump()]
        except ValidationError as err:
            return jsonify(error="VALIDATION_ERROR", details=err.errors()), 422

    try:
        data = ExamAssessmentService.save_or_update_components(
            allocation_id, components_list, g.current_user.id
        )
        if data.get("components"):
            data["component"] = data["components"][0]
        return jsonify(data), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404


@blueprint.get("/lecturer/allocations/<int:allocation_id>/marks")
@require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
def get_allocation_marks(allocation_id: int):
    try:
        data = ExamAssessmentService.get_marks_roster(allocation_id)
        return jsonify(data), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404


@blueprint.post("/lecturer/allocations/<int:allocation_id>/marks/draft")
@require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
def save_draft_marks(allocation_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        schema = MarksDraftBulkSchema.model_validate(payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 422

    try:
        data = ExamAssessmentService.save_draft_marks(
            allocation_id=allocation_id,
            component_id=schema.component_id,
            entries=[e.model_dump() for e in schema.entries],
            actor_user_id=g.current_user.id,
        )
        return jsonify(data), 200
    except PermissionError as exc:
        return jsonify(
            error="MARKS_LOCKED",
            message="Marks are locked. Request unlock from Academic Office."
        ), 423
    except ValueError as exc:
        return jsonify(error="BAD_REQUEST", message=str(exc)), 400


@blueprint.post("/lecturer/allocations/<int:allocation_id>/marks/lock")
@require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
def lock_allocation_marks(allocation_id: int):
    try:
        data = ExamAssessmentService.lock_marks(allocation_id, g.current_user.id)
        return jsonify(data), 200
    except ValueError as exc:
        if str(exc) == "WEIGHT_SUM_NOT_100":
            return jsonify(
                error="WEIGHT_SUM_NOT_100",
                message="Total assessment component weights must equal 100%."
            ), 422
        return jsonify(error="BAD_REQUEST", message=str(exc)), 400


# ─────────────────────────────────────────────────────────────────────────────
# 2. Academic Office Endpoints — Tab 3: Exam Control & Tab 4: Verification & Reports
# ─────────────────────────────────────────────────────────────────────────────

# --- A. Exam Schedules ---
@blueprint.get("/schedules")
@require_auth(roles=["ACADEMIC_OFFICE"])
def list_exam_schedules():
    alloc_id = request.args.get("allocation_id", type=int)
    sem_id = request.args.get("semester_id", type=int)
    data = ExamScheduleService.list_schedules(allocation_id=alloc_id, semester_id=sem_id)
    return jsonify(data), 200


@blueprint.post("/schedules")
@require_auth(roles=["ACADEMIC_OFFICE"])
def create_exam_schedule():
    payload = request.get_json(silent=True) or {}
    try:
        schema = ExamScheduleCreateSchema.model_validate(payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 422

    try:
        data = ExamScheduleService.create_schedule(schema.model_dump(), g.current_user.id)
        return jsonify(data), 201
    except ValueError as exc:
        err_msg = str(exc)
        if "EXAM_ROOM_CONFLICT" in err_msg:
            return jsonify(error="EXAM_ROOM_CONFLICT", message=err_msg), 409
        return jsonify(error="BAD_REQUEST", message=err_msg), 400


@blueprint.delete("/schedules/<int:id>")
@require_auth(roles=["ACADEMIC_OFFICE"])
def delete_exam_schedule(id: int):
    try:
        data = ExamScheduleService.delete_schedule(id, g.current_user.id)
        return jsonify(data), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404


# --- B. Mark Unlock Exception & Moderation ---
@blueprint.post("/marks/unlock")
@require_auth(roles=["ACADEMIC_OFFICE"])
def unlock_marks():
    payload = request.get_json(silent=True) or {}
    try:
        schema = MarksUnlockSchema.model_validate(payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 422

    try:
        data = ExamModerationService.unlock_marks(
            allocation_id=schema.allocation_id,
            component_id=schema.component_id,
            reason=schema.reason,
            actor_user_id=g.current_user.id,
        )
        return jsonify(data), 200
    except ValueError as exc:
        if str(exc) == "ALREADY_PUBLISHED":
            return jsonify(error="ALREADY_PUBLISHED", message="Cannot unlock published marks."), 409
        return jsonify(error="BAD_REQUEST", message=str(exc)), 400


@blueprint.patch("/marks/<int:mark_id>/moderate")
@require_auth(roles=["ACADEMIC_OFFICE"])
def moderate_mark(mark_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        schema = MarksModerateSchema.model_validate(payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 422

    try:
        data = ExamModerationService.moderate_mark(
            mark_id=mark_id,
            moderated_score=schema.moderated_score,
            reason=schema.reason,
            actor_user_id=g.current_user.id,
        )
        return jsonify(data), 200
    except ValueError as exc:
        if str(exc) == "ALREADY_PUBLISHED":
            return jsonify(error="ALREADY_PUBLISHED", message="Cannot moderate published marks."), 409
        return jsonify(error="BAD_REQUEST", message=str(exc)), 400


# --- C. Results Publication ---
@blueprint.post("/results/publish")
@require_auth(roles=["ACADEMIC_OFFICE"])
def publish_results():
    payload = request.get_json(silent=True) or {}
    try:
        schema = ResultsPublishSchema.model_validate(payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 422

    try:
        data = ExamResultService.publish_results(
            semester_id=schema.semester_id,
            program_id=schema.program_id,
            actor_user_id=g.current_user.id,
        )
        return jsonify(data), 200
    except ValueError as exc:
        err_msg = str(exc)
        if "UNFINALIZED_MARKS" in err_msg:
            return jsonify(error="UNFINALIZED_MARKS", message=err_msg), 422
        return jsonify(error="BAD_REQUEST", message=err_msg), 400


# --- D. Official Transcript Streaming ---
@blueprint.get("/transcripts/<int:student_id>/official")
@blueprint.get("/ao/transcripts/<int:student_id>/pdf")
@require_auth(roles=["ACADEMIC_OFFICE"])
def download_official_transcript(student_id: int):
    from modules.finance.services_extended import StudentHoldService
    has_hold, holds = StudentHoldService.has_active_hold(student_id)
    if has_hold:
        return jsonify(
            error="TRANSCRIPT_BLOCKED_BY_HOLD",
            message=f"Official transcript release blocked due to active administrative hold: {holds[0]['reason']}",
            holds=holds
        ), 403
    try:
        student, sem_results, course_grades = ExamResultService.get_transcript_data(
            student_id=student_id, include_unpublished=True
        )
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404

    pdf_bytes = generate_transcript_pdf(
        student=student,
        semester_results=sem_results,
        course_grades=course_grades,
        official=True,
    )

    record_audit(
        action_type="OFFICIAL_TRANSCRIPT_GENERATED",
        target_entity="STUDENT_PROFILE",
        target_entity_id=student_id,
        actor_user_id=g.current_user.id,
    )

    return send_file(
        BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"Official_Transcript_{student.roll_number}.pdf",
    )


# --- E. Verification Requests ---
@blueprint.get("/verifications")
@require_auth(roles=["ACADEMIC_OFFICE"])
def list_verifications():
    status = request.args.get("status")
    data = ExamVerificationService.list_requests(status=status)
    return jsonify(data), 200


@blueprint.patch("/verifications/<int:id>")
@blueprint.patch("/ao/verifications/<int:id>")
@require_auth(roles=["ACADEMIC_OFFICE"])
def process_verification(id: int):
    payload = request.get_json(silent=True) or {}
    if "action" in payload and "status" not in payload:
        payload["status"] = "VERIFIED" if payload["action"] == "APPROVE" else "REJECTED"
    try:
        schema = VerificationProcessSchema.model_validate(payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 422

    try:
        data = ExamVerificationService.process_request(
            request_id=id,
            status=schema.status,
            remarks=schema.remarks,
            actor_user_id=g.current_user.id,
        )
        return jsonify(data), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404


# --- F. Institutional CSV Reports ---
@blueprint.get("/reports/export")
@require_auth(roles=["ACADEMIC_OFFICE"])
def export_report():
    report_type = request.args.get("report_type", "pass_percentage").lower()
    semester_id = request.args.get("semester_id", 1, type=int)

    try:
        csv_bytes = ExamVerificationService.export_report_csv(
            report_type=report_type,
            semester_id=semester_id,
            actor_user_id=g.current_user.id,
        )
    except ValueError as exc:
        return jsonify(error="BAD_REQUEST", message=str(exc)), 400

    return send_file(
        BytesIO(csv_bytes),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"{report_type}_sem{semester_id}.csv",
    )


# ─────────────────────────────────────────────────────────────────────────────
# 3. Student Endpoints — Tab 3: Exams & Results
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.get("/student/overview")
@blueprint.get("/student/results")
@require_auth(roles=["STUDENT"])
def get_student_overview():
    try:
        data = StudentExamService.get_student_overview(user_id=g.current_user.id)
        return jsonify(data), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404


@blueprint.get("/student/hall-ticket")
@require_auth(roles=["STUDENT"])
def get_student_hall_ticket():
    student = StudentProfile.query.filter_by(user_id=g.current_user.id).first()
    if not student:
        return jsonify(error="NOT_FOUND", message="Student profile not found."), 404

    active_sem = Semester.query.filter_by(is_active=True).first()
    active_sem_id = active_sem.id if active_sem else None

    # Server-side Hall Ticket Eligibility Gate
    eligibility = StudentExamService.evaluate_hall_ticket_eligibility(student.id, active_sem_id)
    if not eligibility["eligible"]:
        return jsonify(
            error="HALL_TICKET_BLOCKED",
            eligibility=eligibility
        ), 403

    # Fetch student's upcoming exam schedules
    overview = StudentExamService.get_student_overview(user_id=g.current_user.id)
    schedules = overview.get("exam_schedules", [])

    pdf_bytes = generate_hall_ticket_pdf(
        student=student,
        semester=active_sem,
        exam_schedules=schedules,
    )

    record_audit(
        action_type="HALL_TICKET_DOWNLOADED",
        target_entity="STUDENT_PROFILE",
        target_entity_id=student.id,
        actor_user_id=g.current_user.id,
    )

    return send_file(
        BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"HallTicket_{student.roll_number}.pdf",
    )


@blueprint.get("/student/transcript")
@blueprint.get("/student/transcript/pdf")
@blueprint.get("/student/unofficial-transcript")
@blueprint.get("/student/unofficial-transcript/pdf")
@require_auth(roles=["STUDENT"])
def get_student_unofficial_transcript():
    student = StudentProfile.query.filter_by(user_id=g.current_user.id).first()
    if not student:
        return jsonify(error="NOT_FOUND", message="Student profile not found."), 404

    from modules.finance.services_extended import StudentHoldService
    has_hold, holds = StudentHoldService.has_active_hold(student.id)
    if has_hold:
        return jsonify(
            error="TRANSCRIPT_BLOCKED_BY_HOLD",
            message=f"Transcript generation blocked due to active administrative hold: {holds[0]['reason']}",
            holds=holds
        ), 403

    student, sem_results, course_grades = ExamResultService.get_transcript_data(
        student_id=student.id, include_unpublished=False
    )

    if not sem_results:
        return jsonify(
            error="NO_PUBLISHED_RESULTS",
            message="No published results available yet."
        ), 404

    pdf_bytes = generate_transcript_pdf(
        student=student,
        semester_results=sem_results,
        course_grades=course_grades,
        official=False,
    )

    record_audit(
        action_type="UNOFFICIAL_TRANSCRIPT_DOWNLOADED",
        target_entity="STUDENT_PROFILE",
        target_entity_id=student.id,
        actor_user_id=g.current_user.id,
    )

    return send_file(
        BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"Unofficial_Transcript_{student.roll_number}.pdf",
    )


# ─────────────────────────────────────────────────────────────────────────────
# 4. Public External Direct Verification Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.post("/public/verify")
@public_endpoint
@limiter.limit("5 per minute")
def submit_public_verification():
    payload = request.get_json(silent=True) or {}
    try:
        schema = VerificationRequestPublicSchema.model_validate(payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 422

    data = ExamVerificationService.submit_public_request(
        roll_number=schema.roll_number,
        requester_org=schema.requester_org,
        requester_email=schema.requester_email,
    )
    return jsonify(data), 201


@blueprint.get("/public/verify/<verification_code>")
@public_endpoint
@limiter.limit("10 per minute")
def lookup_public_verification(verification_code: str):
    try:
        data = ExamVerificationService.lookup_public_request(verification_code)
        return jsonify(verification=data, **data), 200
    except ValueError as exc:
        return jsonify(error="VERIFICATION_NOT_FOUND", message="Invalid verification code."), 404

from modules.exams.routes_extended import register_extended_exams_routes
register_extended_exams_routes(blueprint)

from modules.exams.routes_scheduler import register_exam_scheduler_routes
register_exam_scheduler_routes(blueprint)
