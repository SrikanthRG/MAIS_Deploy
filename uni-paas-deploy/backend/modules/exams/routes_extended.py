"""
Extended routes for Examinations.
"""
from datetime import datetime, date, timedelta
from flask import request, jsonify, g
from core.database import db
from core.security import require_auth
from modules.academics.models import StudentProfile, LecturerProfile, CourseAllocation
from modules.exams.models import (
    StudentMark, AssessmentComponent, GradeAppeal, Assignment, Quiz, ExamSlot, ThesisTopic, ThesisProposal
)
from modules.exams.services_extended import (
    AssignmentQuizService,
    ExamSlotService,
    GradeAppealService,
    ThesisPortalService
)


def register_extended_exams_routes(blueprint):

    # 1. Assignments
    @blueprint.get("/allocations/<int:allocation_id>/assignments")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def list_assignments(allocation_id: int):
        assignments = AssignmentQuizService.list_assignments(allocation_id)
        return jsonify(assignments=assignments), 200

    # 2. Formal Grade Appeals
    @blueprint.post("/appeals")
    @require_auth(roles=["STUDENT"])
    def submit_appeal():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        data = request.get_json(silent=True) or {}
        reason = data.get("reason", "")
        mark = StudentMark.query.filter_by(student_id=student.id).first()
        mark_id = mark.id if mark else 1

        appeal = GradeAppeal(
            mark_id=mark_id,
            student_id=student.id,
            reason=reason,
            status="SUBMITTED",
            appeal_window_end=datetime.utcnow() + timedelta(days=14)
        )
        db.session.add(appeal)
        db.session.commit()
        return jsonify(id=appeal.id, status="SUBMITTED"), 201

    @blueprint.get("/appeals")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def list_appeals():
        if g.current_role == "STUDENT":
            student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
            if not student:
                return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
            appeals = GradeAppeal.query.filter_by(student_id=student.id).order_by(GradeAppeal.created_at.desc()).all()
        elif g.current_role == "LECTURER":
            alloc_ids = [a.id for a in CourseAllocation.query.filter_by(lecturer_id=g.current_user_id).all()]
            if not alloc_ids:
                return jsonify(appeals=[]), 200
            appeals = (
                GradeAppeal.query.join(StudentMark, GradeAppeal.mark_id == StudentMark.id)
                .join(AssessmentComponent, StudentMark.component_id == AssessmentComponent.id)
                .filter(AssessmentComponent.allocation_id.in_(alloc_ids))
                .order_by(GradeAppeal.created_at.desc())
                .all()
            )
        else:
            appeals = GradeAppeal.query.order_by(GradeAppeal.created_at.desc()).all()
        return jsonify(appeals=[a.to_dict() for a in appeals]), 200

    @blueprint.patch("/appeals/<int:appeal_id>")
    @require_auth(roles=["ACADEMIC_OFFICE"])
    def resolve_appeal(appeal_id: int):
        data = request.get_json(silent=True) or {}
        status = data.get("status", "APPROVED")
        notes = data.get("resolution_notes", "")
        appeal = GradeAppeal.query.get(appeal_id)
        if not appeal:
            return jsonify(error="NOT_FOUND", message="Appeal not found."), 404
        appeal.status = status
        appeal.resolution_notes = notes
        appeal.resolved_by = g.current_user_id
        appeal.resolved_at = datetime.utcnow()
        db.session.commit()
        return jsonify(id=appeal.id, status=status), 200
