"""
Extended routes for Finance & Cross-Cutting:
- Scholarships (Merit/Social/Departmental)
- Student Administrative Holds (Enrolment & Transcript blockers)
- Office Hours & Advising Consultations
- Messaging & Academic Helpdesk Tickets
- Strictly Anonymous Course Evaluations
"""
from flask import request, jsonify, g
from core.security import require_auth
from modules.academics.models import StudentProfile, LecturerProfile
from modules.finance.services_extended import (
    ScholarshipService,
    StudentHoldService,
    OfficeHourService,
    MessagingHelpdeskService,
    EvaluationService
)


def register_extended_finance_routes(blueprint):

    # 1. Scholarships
    @blueprint.get("/student/scholarships")
    @require_auth(roles=["STUDENT"])
    def get_student_scholarships():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        scholarships = ScholarshipService.get_student_scholarships(student.id)
        return jsonify(scholarships=scholarships), 200

    @blueprint.get("/scholarships")
    @require_auth(roles=["ACADEMIC_OFFICE", "ID_ADMIN"])
    def list_all_scholarships():
        semester = request.args.get("semester")
        scholarships = ScholarshipService.list_all_scholarships(semester=semester)
        return jsonify(scholarships=scholarships), 200

    @blueprint.post("/scholarships/award")
    @require_auth(roles=["ACADEMIC_OFFICE"])
    def award_scholarship():
        data = request.get_json(silent=True) or {}
        student_id = data.get("student_id")
        scholarship_type = data.get("scholarship_type", "MERIT")
        amount = float(data.get("amount", 0.0))
        currency = data.get("currency", "EUR")
        semester = data.get("semester", "WS2026/27")
        notes = data.get("notes")
        if not student_id or amount <= 0:
            return jsonify(error="INVALID_REQUEST", message="student_id and valid amount required."), 400
        try:
            res = ScholarshipService.award_scholarship(
                student_id=student_id,
                scholarship_type=scholarship_type,
                amount=amount,
                currency=currency,
                semester=semester,
                awarded_by=g.current_user_id,
                notes=notes
            )
            return jsonify(res), 201
        except Exception as exc:
            return jsonify(error="AWARD_FAILED", message=str(exc)), 400

    # 2. Student Administrative Holds
    @blueprint.get("/student/holds")
    @require_auth(roles=["STUDENT"])
    def get_student_holds():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        holds = StudentHoldService.list_holds(student_id=student.id, active_only=True)
        return jsonify(holds=holds), 200

    @blueprint.get("/holds")
    @require_auth(roles=["ACADEMIC_OFFICE", "ID_ADMIN"])
    def list_all_holds():
        student_id = request.args.get("student_id", type=int)
        active_only = request.args.get("active_only", "true").lower() == "true"
        holds = StudentHoldService.list_holds(student_id=student_id, active_only=active_only)
        return jsonify(holds=holds), 200

    @blueprint.post("/holds")
    @require_auth(roles=["ACADEMIC_OFFICE", "ID_ADMIN"])
    def place_hold():
        data = request.get_json(silent=True) or {}
        student_id = data.get("student_id")
        hold_type = data.get("hold_type", "FINANCIAL")
        reason = data.get("reason", "")
        if not student_id or not reason:
            return jsonify(error="INVALID_REQUEST", message="student_id and reason required."), 400
        try:
            res = StudentHoldService.place_hold(student_id, hold_type, reason, g.current_user_id)
            return jsonify(res), 201
        except Exception as exc:
            return jsonify(error="HOLD_FAILED", message=str(exc)), 400

    @blueprint.post("/holds/<int:hold_id>/resolve")
    @require_auth(roles=["ACADEMIC_OFFICE", "ID_ADMIN"])
    def resolve_hold(hold_id: int):
        try:
            res = StudentHoldService.resolve_hold(hold_id, g.current_user_id)
            return jsonify(res), 200
        except ValueError as exc:
            return jsonify(error="NOT_FOUND", message=str(exc)), 404

    # 3. Office Hours & Advising Consultations
    @blueprint.get("/office-hours")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def list_available_office_hours():
        slots = OfficeHourService.list_all_available_slots()
        return jsonify(office_hours=slots), 200

    @blueprint.get("/lecturer/office-hours")
    @require_auth(roles=["LECTURER"])
    def get_lecturer_office_hours():
        lecturer = LecturerProfile.query.filter_by(user_id=g.current_user_id).first()
        if not lecturer:
            return jsonify(error="NOT_FOUND", message="Lecturer profile not found."), 404
        slots = OfficeHourService.list_lecturer_slots(lecturer.id)
        return jsonify(slots=slots), 200

    @blueprint.post("/lecturer/office-hours")
    @require_auth(roles=["LECTURER"])
    def create_office_hour_slot():
        lecturer = LecturerProfile.query.filter_by(user_id=g.current_user_id).first()
        if not lecturer:
            return jsonify(error="NOT_FOUND", message="Lecturer profile not found."), 404
        data = request.get_json(silent=True) or {}
        day_of_week = data.get("day_of_week")
        start_time = data.get("start_time")
        end_time = data.get("end_time")
        location = data.get("location", lecturer.office_room or "Office")
        max_students = int(data.get("max_students", 5))
        if not day_of_week or not start_time or not end_time:
            return jsonify(error="INVALID_REQUEST", message="day_of_week, start_time, end_time required."), 400
        res = OfficeHourService.create_slot(lecturer.id, day_of_week, start_time, end_time, location, max_students)
        return jsonify(res), 201

    @blueprint.post("/office-hours/<int:slot_id>/book")
    @require_auth(roles=["STUDENT"])
    def book_office_hour(slot_id: int):
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        data = request.get_json(silent=True) or {}
        topic = data.get("topic", "Consultation")
        try:
            res = OfficeHourService.book_slot(slot_id, student.id, topic)
            return jsonify(res), 201
        except ValueError as exc:
            return jsonify(error="BOOKING_FAILED", message=str(exc)), 400

    @blueprint.get("/student/office-hour-bookings")
    @require_auth(roles=["STUDENT"])
    def list_student_office_hour_bookings():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        bookings = OfficeHourService.list_student_bookings(student.id)
        return jsonify(bookings=bookings), 200

    # 4. Messaging & Academic Helpdesk
    @blueprint.get("/messages")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def list_messages():
        folder = request.args.get("folder", "inbox")
        messages = MessagingHelpdeskService.list_user_messages(g.current_user_id, folder=folder)
        return jsonify(messages=messages), 200

    @blueprint.post("/messages")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def send_message():
        data = request.get_json(silent=True) or {}
        recipient_id = data.get("recipient_id")
        subject = data.get("subject")
        body = data.get("body")
        parent_id = data.get("parent_id")
        if not recipient_id or not subject or not body:
            return jsonify(error="INVALID_REQUEST", message="recipient_id, subject, and body required."), 400
        res = MessagingHelpdeskService.send_message(g.current_user_id, recipient_id, subject, body, parent_id=parent_id)
        return jsonify(res), 201

    @blueprint.patch("/messages/<int:message_id>/read")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def mark_message_read(message_id: int):
        ok = MessagingHelpdeskService.mark_message_read(message_id, g.current_user_id)
        if not ok:
            return jsonify(error="NOT_FOUND", message="Message not found or not recipient."), 404
        return jsonify(status="SUCCESS"), 200

    @blueprint.get("/helpdesk/tickets")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def list_helpdesk_tickets():
        student_id = None
        if g.current_role == "STUDENT":
            student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
            if not student:
                return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
            student_id = student.id
        tickets = MessagingHelpdeskService.list_helpdesk_tickets(student_id=student_id)
        return jsonify(tickets=tickets), 200

    @blueprint.post("/helpdesk/tickets")
    @require_auth(roles=["STUDENT"])
    def submit_helpdesk_ticket():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        data = request.get_json(silent=True) or {}
        category = data.get("category", "GENERAL")
        subject = data.get("subject")
        description = data.get("description")
        if not subject or not description:
            return jsonify(error="INVALID_REQUEST", message="subject and description required."), 400
        res = MessagingHelpdeskService.create_helpdesk_ticket(student.id, category, subject, description)
        return jsonify(res), 201

    @blueprint.patch("/helpdesk/tickets/<int:ticket_id>")
    @require_auth(roles=["ACADEMIC_OFFICE", "ID_ADMIN"])
    def resolve_helpdesk_ticket(ticket_id: int):
        data = request.get_json(silent=True) or {}
        status = data.get("status", "RESOLVED")
        resolution_notes = data.get("resolution_notes", "")
        try:
            res = MessagingHelpdeskService.resolve_helpdesk_ticket(ticket_id, status, resolution_notes, g.current_user_id)
            return jsonify(res), 200
        except ValueError as exc:
            return jsonify(error="NOT_FOUND", message=str(exc)), 404

    # 5. Course Evaluations (Strictly Anonymized)
    @blueprint.post("/evaluations")
    @require_auth(roles=["STUDENT"])
    def submit_evaluation():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        data = request.get_json(silent=True) or {}
        allocation_id = data.get("allocation_id")
        rating_teaching = int(data.get("rating_teaching", 5))
        rating_materials = int(data.get("rating_materials", 5))
        rating_fairness = int(data.get("rating_fairness", 5))
        comments = data.get("comments")
        if not allocation_id:
            return jsonify(error="INVALID_REQUEST", message="allocation_id required."), 400
        try:
            res = EvaluationService.submit_evaluation(
                allocation_id=allocation_id,
                student_id=student.id,
                rating_teaching=rating_teaching,
                rating_materials=rating_materials,
                rating_fairness=rating_fairness,
                comments=comments
            )
            return jsonify(res), 201
        except ValueError as exc:
            return jsonify(error="EVALUATION_FAILED", message=str(exc)), 400

    @blueprint.get("/evaluations/completed")
    @require_auth(roles=["STUDENT"])
    def get_completed_evaluations():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        alloc_ids = EvaluationService.get_completed_allocations_for_student(student.id)
        return jsonify(completed_allocation_ids=alloc_ids), 200

    @blueprint.get("/allocations/<int:allocation_id>/evaluations")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def get_evaluation_summary(allocation_id: int):
        summary = EvaluationService.get_course_evaluation_summary(allocation_id)
        return jsonify(summary=summary), 200