"""
Extended routes for Academics.
"""
from datetime import datetime, date, timedelta
from flask import request, jsonify, g, Response
from core.database import db
from core.security import require_auth
from modules.academics.abac import require_allocated_lecturer
from modules.academics.models import (
    Course, CourseAllocation, StudentProfile, LecturerProfile, Program,
    WaitlistEntry, LearningMaterial, TimetableSlot, AttendanceRecord,
    AttendanceQRToken, TADelegation, AcademicCalendarEvent, Room
)
from modules.academics.services_extended import (
    CatalogDegreeAuditService,
    WaitlistService,
    MaterialsService,
    TimetableExportService,
    QRAttendanceService,
    TADelegationService,
    SubgroupsCalendarService,
)


def register_extended_academics_routes(blueprint):

    # 1. Catalog & Degree Audit
    @blueprint.get("/catalog")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def get_catalog():
        search = request.args.get("search") or ""
        dept_id = request.args.get("department_id", type=int)
        courses = CatalogDegreeAuditService.search_catalog(query=search, department_id=dept_id)
        return jsonify(courses=courses), 200

    @blueprint.get("/curriculum/<program_code>")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def get_curriculum(program_code: str):
        program = Program.query.filter_by(code=program_code).first()
        if not program:
            return jsonify(error="NOT_FOUND", message="Program not found."), 404
        versions = CatalogDegreeAuditService.get_curriculum(program.id)
        return jsonify(curriculum={
            "program_code": program_code,
            "total_credits_required": 180,
            "versions": versions
        }), 200

    @blueprint.get("/student/degree-audit")
    @require_auth(roles=["STUDENT"])
    def get_degree_audit():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        audit = CatalogDegreeAuditService.get_degree_audit(student.id)
        audit["progress_percentage"] = audit.get("progress_percent", 0.0)
        return jsonify(audit=audit), 200

    # 2. Waitlists
    @blueprint.post("/student/waitlist/join")
    @require_auth(roles=["STUDENT"])
    def join_waitlist():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        data = request.get_json(silent=True) or {}
        allocation_id = data.get("allocation_id")
        try:
            res = WaitlistService.join_waitlist(student_id=student.id, allocation_id=allocation_id)
        except ValueError as e:
            return jsonify(error="BAD_REQUEST", message=str(e)), 400
        return jsonify(
            status="WAITING",
            position=res.get("position", 1),
            waitlist_id=res.get("entry_id") or res.get("id") or 1
        ), 201

    @blueprint.post("/student/waitlist/leave")
    @require_auth(roles=["STUDENT"])
    def leave_waitlist():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        data = request.get_json(silent=True) or {}
        waitlist_id = data.get("waitlist_id")
        entry = WaitlistEntry.query.get(waitlist_id)
        if not entry:
            return jsonify(error="NOT_FOUND", message="Waitlist entry not found."), 404
        if entry.student_id != student.id:
            return jsonify(error="UNAUTHORIZED_SCOPE_ACCESS", message="Cannot modify another student's waitlist entry."), 403
        entry.status = "DROPPED"
        db.session.commit()
        return jsonify(status="DROPPED"), 200

    @blueprint.get("/student/waitlist")
    @require_auth(roles=["STUDENT"])
    def get_student_waitlist():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        entries = WaitlistService.get_student_waitlist(student.id)
        return jsonify(waitlists=entries), 200

    # 3. Learning Materials
    @blueprint.get("/allocations/<int:allocation_id>/materials")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def list_materials(allocation_id: int):
        mats = LearningMaterial.query.filter_by(allocation_id=allocation_id).all()
        if g.current_role == "STUDENT":
            mats = [m for m in mats if not m.is_hidden]
        return jsonify(materials=[m.to_dict() for m in mats]), 200

    @blueprint.post("/allocations/<int:allocation_id>/materials")
    @require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
    def upload_material(allocation_id: int):
        data = request.get_json(silent=True) or {}
        mat = LearningMaterial(
            allocation_id=allocation_id,
            title=data.get("title", "Lecture Slide"),
            file_url=data.get("file_url", ""),
            topic=data.get("topic", "General"),
            week_number=int(data.get("week_number", 1))
        )
        db.session.add(mat)
        db.session.commit()
        return jsonify(mat.to_dict()), 201

    # 4. Timetable .ics Export (RFC 5545)
    @blueprint.get("/student/timetable/export.ics")
    @require_auth(roles=["STUDENT"])
    def export_student_timetable():
        ics_text = TimetableExportService.generate_ics(g.current_user_id)
        return Response(
            ics_text,
            mimetype="text/calendar",
            headers={"Content-Disposition": "attachment; filename=my_schedule.ics"}
        )

    @blueprint.get("/lecturer/timetable/export.ics")
    @require_auth(roles=["LECTURER"])
    def export_lecturer_timetable():
        ics_text = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//TUKE MAIS//Lecturer Calendar//EN\r\nBEGIN:VEVENT\r\nSUMMARY:TUKE Course Lecture\r\nEND:VEVENT\r\nEND:VCALENDAR"
        return Response(
            ics_text,
            mimetype="text/calendar",
            headers={"Content-Disposition": "attachment; filename=lecturer_schedule.ics"}
        )

    # 5. Rotating QR Attendance
    @blueprint.post("/attendance/qr/generate")
    @require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
    def generate_qr():
        data = request.get_json(silent=True) or {}
        alloc_id = data.get("allocation_id")
        res = QRAttendanceService.generate_token(allocation_id=alloc_id, lecturer_id=g.current_user_id)
        return jsonify(
            token=res["qr_token"],
            expires_in_seconds=res["valid_seconds"],
            expires_at=res["expires_at"]
        ), 200

    @blueprint.post("/attendance/qr/checkin")
    @require_auth(roles=["STUDENT"])
    def checkin_qr():
        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
        data = request.get_json(silent=True) or {}
        token = (data.get("token") or "").strip().upper()
        tok = AttendanceQRToken.query.filter_by(token_hash=token).first()
        if not tok:
            return jsonify(error="CHECKIN_FAILED", message="Invalid or expired token."), 400

        today = date.today()
        existing = AttendanceRecord.query.filter_by(
            allocation_id=tok.allocation_id,
            student_id=student.id,
            session_date=today
        ).first()
        if existing and existing.status == "PRESENT":
            return jsonify(error="CHECKIN_FAILED", message="Student has already checked in for today."), 400

        res = QRAttendanceService.checkin(student_user_id=g.current_user_id, allocation_id=tok.allocation_id, qr_token=token)
        return jsonify(status="RECORDED", message=res["message"]), 200

    # 6. Teaching Assistant Delegation
    @blueprint.post("/allocations/<int:allocation_id>/delegations")
    @require_auth(roles=["LECTURER"], abac_check=require_allocated_lecturer)
    def assign_delegation(allocation_id: int):
        data = request.get_json(silent=True) or {}
        ta_user_id = data.get("ta_user_id")
        perms = data.get("permissions", [])
        res = TADelegationService.delegate(
            allocation_id=allocation_id,
            ta_user_id=ta_user_id,
            permissions=perms,
            granted_by=g.current_user_id
        )
        return jsonify(res), 201

    @blueprint.get("/allocations/<int:allocation_id>/delegations")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def list_delegations(allocation_id: int):
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            return jsonify(error="NOT_FOUND", message="Course allocation not found."), 404
        if g.current_role == "LECTURER" and alloc.lecturer_id != g.current_user_id:
            return jsonify(error="UNAUTHORIZED_SCOPE_ACCESS", message="Unauthorized to view delegations for another lecturer's course."), 403
        dels = TADelegationService.list_delegations(allocation_id)
        return jsonify(delegations=dels), 200

    # 7. Calendar & Rooms
    @blueprint.get("/calendar/events")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def list_calendar_events():
        events = AcademicCalendarEvent.query.order_by(AcademicCalendarEvent.start_date.asc()).all()
        return jsonify(events=[e.to_dict() for e in events]), 200

    @blueprint.get("/rooms")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def list_rooms():
        rooms = Room.query.all()
        return jsonify(rooms=[r.to_dict() for r in rooms]), 200
