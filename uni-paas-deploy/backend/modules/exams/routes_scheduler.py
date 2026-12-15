"""
Exams Scheduler Routes.
Provides lecturer exam scheduling with strict fixed exam months enforcement,
conflict detection, and room suggestions.
"""
from datetime import datetime, date
from flask import request, jsonify, g
from core.database import db
from core.security import require_auth
from core.audit import record_audit
from modules.exams.models import ExamSchedule
from modules.academics.models import CourseAllocation, Course, Semester, Room, Enrollment


def register_exam_scheduler_routes(blueprint):

    @blueprint.post("/lecturer/schedule")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def schedule_exam():
        """
        Schedules an exam session.
        Enforces fixed exam months:
          - WT (Winter Term) must be in January or February (months 1-2).
          - ST (Summer Term) must be in May or June (months 5-6).
        Checks for room and lecturer conflicts and returns 409 with suggested free rooms.
        """
        data = request.get_json(silent=True) or {}
        alloc_id = data.get("allocation_id")
        if not alloc_id:
            return jsonify(error="BAD_REQUEST", message="allocation_id is required."), 400

        alloc = CourseAllocation.query.get(alloc_id)
        if not alloc:
            return jsonify(error="NOT_FOUND", message="Course allocation not found."), 404

        if g.current_role == "LECTURER" and alloc.lecturer_id != g.current_user_id:
            return jsonify(error="FORBIDDEN", message="You may only schedule exams for your assigned courses."), 403

        exam_date_str = (data.get("exam_date") or "").strip()
        if not exam_date_str:
            return jsonify(error="BAD_REQUEST", message="exam_date is required."), 400

        try:
            exam_date_val = datetime.strptime(exam_date_str, "%Y-%m-%d").date()
        except ValueError:
            return jsonify(error="BAD_REQUEST", message="exam_date must be in YYYY-MM-DD format."), 400

        start_time = (data.get("start_time") or "09:00").strip()
        end_time = (data.get("end_time") or "11:00").strip()
        exam_type = (data.get("exam_type") or "END_SEMESTER").strip().upper()
        if exam_type not in ["END_SEMESTER", "MID_SEMESTER"]:
            exam_type = "END_SEMESTER"

        # 1. Enforce Fixed Exam Months for End Semester exams
        if exam_type == "END_SEMESTER":
            is_wt = False
            is_st = False
            if alloc.course and alloc.course.term:
                is_wt = alloc.course.term.upper() == "WT"
                is_st = alloc.course.term.upper() == "ST"
            if not is_wt and not is_st and alloc.semester:
                sem_code = alloc.semester.code.upper()
                is_wt = "WT" in sem_code
                is_st = "ST" in sem_code

            if is_wt and exam_date_val.month not in [1, 2]:
                return jsonify(
                    error="OUTSIDE_EXAM_MONTHS",
                    message="Winter Term (WT) end-semester exams must be scheduled in January or February (months 1-2)."
                ), 422
            elif is_st and exam_date_val.month not in [5, 6]:
                return jsonify(
                    error="OUTSIDE_EXAM_MONTHS",
                    message="Summer Term (ST) end-semester exams must be scheduled in May or June (months 5-6)."
                ), 422

        # Resolve Room
        room_id = data.get("room_id")
        room_name = (data.get("room") or "").strip()
        room_obj = None
        if room_id:
            room_obj = Room.query.get(room_id)
            if room_obj:
                room_name = room_obj.room_code
        elif room_name:
            room_obj = Room.query.filter(
                (Room.room_code == room_name) | (Room.room_number == room_name)
            ).first()

        if not room_name and room_obj:
            room_name = room_obj.room_code
        if not room_name:
            room_name = "PK2-101"

        # Helper to find free rooms
        def get_free_exam_rooms():
            booked = ExamSchedule.query.filter(
                ExamSchedule.exam_date == exam_date_val,
                ExamSchedule.start_time < end_time,
                ExamSchedule.end_time > start_time
            ).all()
            booked_rooms = {b.room for b in booked}
            all_rooms = Room.query.order_by(Room.capacity.desc()).all()
            avail = [r for r in all_rooms if r.room_code not in booked_rooms]
            return [r.to_dict() for r in avail[:6]]

        # 2. Check Room Overlap Conflict
        room_conflicts = ExamSchedule.query.filter(
            ExamSchedule.exam_date == exam_date_val,
            ExamSchedule.room == room_name,
            ExamSchedule.start_time < end_time,
            ExamSchedule.end_time > start_time
        ).all()

        if room_conflicts:
            conf = room_conflicts[0]
            suggested = get_free_exam_rooms()
            return jsonify({
                "error": "EXAM_ROOM_CONFLICT",
                "conflict_type": "ROOM_CONFLICT",
                "message": f"Room '{room_name}' is already occupied on {exam_date_str} ({conf.start_time}-{conf.end_time}).",
                "suggested_free_rooms": suggested
            }), 409

        # 3. Check Lecturer Overlap Conflict
        lect_conflicts = ExamSchedule.query.join(CourseAllocation, ExamSchedule.allocation_id == CourseAllocation.id).filter(
            CourseAllocation.lecturer_id == alloc.lecturer_id,
            ExamSchedule.exam_date == exam_date_val,
            ExamSchedule.start_time < end_time,
            ExamSchedule.end_time > start_time
        ).all()
        if lect_conflicts:
            conf = lect_conflicts[0]
            return jsonify({
                "error": "EXAM_LECTURER_CONFLICT",
                "conflict_type": "LECTURER_CONFLICT",
                "message": f"Lecturer already has an exam scheduled on {exam_date_str} ({conf.start_time}-{conf.end_time}).",
                "suggested_free_rooms": []
            }), 409

        # Create schedule
        sched = ExamSchedule(
            allocation_id=alloc.id,
            exam_date=exam_date_val,
            start_time=start_time,
            end_time=end_time,
            room=room_name,
            room_id=room_obj.id if room_obj else None,
            exam_type=exam_type
        )
        db.session.add(sched)
        db.session.flush()
        record_audit("EXAM_SCHEDULE_CREATED", "EXAM_SCHEDULE", sched.id, after_state=sched.to_dict(), actor_user_id=g.current_user_id)
        db.session.commit()
        return jsonify(status="SCHEDULED", schedule=sched.to_dict()), 201

    @blueprint.delete("/lecturer/schedule/<int:slot_id>")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def delete_lecturer_exam_schedule(slot_id: int):
        sched = ExamSchedule.query.get(slot_id)
        if not sched:
            return jsonify(error="NOT_FOUND", message="Exam schedule not found."), 404

        alloc = CourseAllocation.query.get(sched.allocation_id)
        if g.current_role == "LECTURER" and alloc and alloc.lecturer_id != g.current_user_id:
            return jsonify(error="FORBIDDEN", message="You may only remove exam schedules for your assigned courses."), 403

        before = sched.to_dict()
        db.session.delete(sched)
        record_audit("EXAM_SCHEDULE_DELETED", "EXAM_SCHEDULE", slot_id, before_state=before, actor_user_id=g.current_user_id)
        db.session.commit()
        return jsonify(status="DELETED", schedule_id=slot_id), 200
