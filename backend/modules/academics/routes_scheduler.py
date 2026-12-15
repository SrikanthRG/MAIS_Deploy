"""
backend/modules/academics/routes_scheduler.py
Dedicated routes for Visual-Occupancy Class Scheduler and School-Wide Hierarchical Calendar.
"""
from datetime import datetime
from flask import request, jsonify, g, Response
from core.security import require_auth
from modules.academics.scheduler_service import (
    SchedulerService, SchedulerConflictException, STANDARDIZED_TIME_BLOCKS, DAYS_OF_WEEK
)
from modules.academics.calendar_service import CalendarService
from modules.academics.models import Room, CourseAllocation, TimetableSlot


def register_scheduler_routes(blueprint):

    # ── 1. Room Catalog ────────────────────────────────────────────────────────
    @blueprint.get("/rooms")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def get_rooms():
        """Returns all rooms with full attributes, capacity, and equipment."""
        rooms = Room.query.order_by(Room.building.asc(), Room.room_code.asc()).all()
        return jsonify(rooms=[r.to_dict() for r in rooms]), 200

    # ── 2. Visual-Occupancy Matrix ─────────────────────────────────────────────
    @blueprint.get("/scheduler/occupancy")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def get_scheduler_occupancy():
        """
        Returns full Visual-Occupancy Matrix (Rooms x Time Blocks) across ALL faculties with
        color-coded statuses (FREE, OCCUPIED_CLASS, OCCUPIED_EXAM, LECTURER_CONFLICT, GROUP_CONFLICT, CAPACITY_TOO_SMALL).
        """
        semester_id = request.args.get("semester_id", type=int)
        day_of_week = request.args.get("day_of_week", default="ALL")
        allocation_id = request.args.get("allocation_id", type=int)
        building = request.args.get("building")
        room_type = request.args.get("room_type")
        facility = request.args.get("facility")
        faculty = request.args.get("faculty")
        min_capacity = request.args.get("min_capacity", type=int)
        specific_date = request.args.get("specific_date") or request.args.get("date")

        # If actor is lecturer and provided allocation_id, verify ownership
        if g.current_role == "LECTURER" and allocation_id:
            alloc = CourseAllocation.query.get(allocation_id)
            if alloc and alloc.lecturer_id != g.current_user_id:
                return jsonify(error="FORBIDDEN", message="You may only query occupancy for your assigned courses."), 403

        try:
            matrix_data = SchedulerService.get_occupancy_matrix(
                semester_id=semester_id,
                day_of_week=day_of_week,
                allocation_id=allocation_id,
                building=building,
                room_type=room_type,
                facility=facility,
                faculty=faculty,
                min_capacity=min_capacity,
                specific_date=specific_date,
            )
            return jsonify(matrix_data), 200
        except Exception as e:
            return jsonify(error="SCHEDULER_ERROR", message=str(e)), 500

    # ── 3. Auto-Free Suggestions ──────────────────────────────────────────────
    @blueprint.get("/scheduler/free-options")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def get_scheduler_free_options():
        """
        Returns guaranteed conflict-free timings and ranked recommended (time, room) pairs.
        """
        allocation_id = request.args.get("allocation_id", type=int)
        if not allocation_id:
            return jsonify(error="BAD_REQUEST", message="allocation_id query parameter is required."), 400

        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            return jsonify(error="NOT_FOUND", message=f"Course allocation {allocation_id} not found."), 404

        if g.current_role == "LECTURER" and alloc.lecturer_id != g.current_user_id:
            return jsonify(error="FORBIDDEN", message="You may only query options for your assigned courses."), 403

        semester_id = request.args.get("semester_id", type=int) or alloc.semester_id
        day_of_week = request.args.get("day_of_week")
        slot_type = request.args.get("slot_type", default="LECTURE")
        room_type = request.args.get("room_type")
        facility = request.args.get("facility")
        faculty = request.args.get("faculty")
        specific_date = request.args.get("specific_date") or request.args.get("date")

        try:
            options = SchedulerService.get_free_options(
                allocation_id=allocation_id,
                semester_id=semester_id,
                day_of_week=day_of_week,
                slot_type=slot_type,
                room_type=room_type,
                facility=facility,
                faculty=faculty,
                specific_date=specific_date,
            )
            return jsonify(options), 200
        except ValueError as ve:
            return jsonify(error="NOT_FOUND", message=str(ve)), 404
        except Exception as e:
            return jsonify(error="SCHEDULER_ERROR", message=str(e)), 500

    # ── 4. Safe Class Booking ──────────────────────────────────────────────────
    @blueprint.post("/scheduler/book")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def book_scheduler_slot():
        """
        Atomically books a class slot enforcing 4-tier conflict blockers:
        409 ROOM_CONFLICT | LECTURER_CONFLICT | STUDENT_GROUP_CONFLICT | CAPACITY_INSUFFICIENT
        Automatically attaches suggested_free_rooms and suggested_free_timings to 409 responses.
        """
        data = request.get_json(silent=True) or {}
        alloc_id = data.get("allocation_id")
        room_id = data.get("room_id")
        day_of_week = data.get("day_of_week")
        start_time = data.get("start_time")
        end_time = data.get("end_time")
        slot_type = data.get("slot_type", "LECTURE")
        specific_date = data.get("specific_date") or data.get("date")

        if not all([alloc_id, room_id, day_of_week, start_time, end_time]):
            return jsonify(error="BAD_REQUEST", message="allocation_id, room_id, day_of_week, start_time, and end_time are required."), 400

        alloc = CourseAllocation.query.get(alloc_id)
        if not alloc:
            return jsonify(error="NOT_FOUND", message=f"Allocation {alloc_id} not found."), 404

        if g.current_role == "LECTURER" and alloc.lecturer_id != g.current_user_id:
            return jsonify(error="FORBIDDEN", message="You may only book slots for your assigned courses."), 403

        try:
            slot_data = SchedulerService.book_slot(
                allocation_id=alloc_id,
                room_id=room_id,
                day_of_week=day_of_week,
                start_time=start_time,
                end_time=end_time,
                slot_type=slot_type,
                actor_user_id=g.current_user_id,
                actor_role=g.current_role,
                specific_date=specific_date,
            )
            return jsonify(message="Slot booked successfully", slot=slot_data), 201

        except SchedulerConflictException as ce:
            return jsonify({
                "error": ce.conflict_type,
                "conflict_type": ce.conflict_type,
                "message": ce.message,
                "reason": ce.message,
                "suggested_free_rooms": ce.suggested_free_rooms,
                "suggested_free_timings": ce.suggested_free_timings,
            }), 409
        except ValueError as ve:
            return jsonify(error="BAD_REQUEST", message=str(ve)), 400
        except Exception as e:
            return jsonify(error="SCHEDULER_ERROR", message=str(e)), 500

    @blueprint.delete("/scheduler/book/<int:slot_id>")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def delete_scheduler_slot(slot_id: int):
        """Removes a timetable slot with ownership check and audit logging."""
        slot = TimetableSlot.query.get(slot_id)
        if not slot:
            return jsonify(error="NOT_FOUND", message=f"Slot {slot_id} not found."), 404

        if g.current_role == "LECTURER" and slot.allocation.lecturer_id != g.current_user_id:
            return jsonify(error="FORBIDDEN", message="You may only delete slots for your assigned courses."), 403

        try:
            SchedulerService.delete_slot(
                slot_id=slot_id,
                actor_user_id=g.current_user_id,
                actor_role=g.current_role,
            )
            return jsonify(message="Slot removed successfully", slot_id=slot_id), 200
        except Exception as e:
            return jsonify(error="SCHEDULER_ERROR", message=str(e)), 500

    # ── Legacy Endpoints Preservation ──────────────────────────────────────────
    @blueprint.post("/lecturer/schedule")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def legacy_schedule_class():
        """Redirects legacy schedule requests through the safe booking engine."""
        data = request.get_json(silent=True) or {}
        alloc_id = data.get("allocation_id")
        room_id = data.get("room_id")
        room_name = (data.get("room") or "").strip()

        if not room_id and room_name:
            r = Room.query.filter((Room.room_code == room_name) | (Room.room_number == room_name)).first()
            if r:
                room_id = r.id

        if not room_id:
            fallback_room = Room.query.first()
            room_id = fallback_room.id if fallback_room else 1

        day_of_week = (data.get("day_of_week") or "MON").upper()
        start_time = data.get("start_time") or "09:00"
        end_time = data.get("end_time") or "10:30"
        slot_type = data.get("slot_type", "LECTURE")

        try:
            slot_data = SchedulerService.book_slot(
                allocation_id=alloc_id,
                room_id=room_id,
                day_of_week=day_of_week,
                start_time=start_time,
                end_time=end_time,
                slot_type=slot_type,
                actor_user_id=g.current_user_id,
                actor_role=g.current_role,
                enforce_capacity=False,
            )
            return jsonify(status="SCHEDULED", slot=slot_data), 201
        except SchedulerConflictException as ce:
            return jsonify({
                "error": ce.conflict_type,
                "conflict_type": ce.conflict_type,
                "message": ce.message,
                "reason": ce.message,
                "suggested_free_rooms": ce.suggested_free_rooms,
                "suggested_free_timings": ce.suggested_free_timings,
            }), 409

    @blueprint.delete("/lecturer/schedule/<int:slot_id>")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def legacy_delete_class(slot_id: int):
        slot = TimetableSlot.query.get(slot_id)
        if not slot:
            return jsonify(error="NOT_FOUND", message="Timetable slot not found."), 404
        if g.current_role == "LECTURER" and slot.allocation.lecturer_id != g.current_user_id:
            return jsonify(error="FORBIDDEN", message="You may only remove classes from your own assigned courses."), 403
        SchedulerService.delete_slot(slot_id=slot_id, actor_user_id=g.current_user_id, actor_role=g.current_role)
        return jsonify(status="DELETED", slot_id=slot_id), 200

    # ── 5. School-Wide Hierarchical Calendar ───────────────────────────────────
    @blueprint.get("/calendar")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def get_school_calendar():
        """
        Hierarchical Calendar endpoint (Semester > Month > Week) supporting
        multi-course filtering, degree selection, and real-date timetable expansion.
        """
        semester_id = request.args.get("semester_id", type=int)
        degree_id = request.args.get("degree_id", type=int) or request.args.get("program_id", type=int)
        course_ids_str = request.args.get("course_ids")
        course_ids = None
        if course_ids_str:
            try:
                course_ids = [int(cid.strip()) for cid in course_ids_str.split(",") if cid.strip()]
            except ValueError:
                pass

        room_id = request.args.get("room_id", type=int)
        faculty_code = (request.args.get("faculty_code") or request.args.get("faculty") or "").strip() or None
        my_courses_only = request.args.get("my_courses_only", "").lower() in ("true", "1", "yes")
        view = request.args.get("view", default="semester").lower()
        month_str = request.args.get("month")
        year_str = request.args.get("year")
        if year_str and month_str and "-" not in str(month_str):
            try:
                month_str = f"{int(year_str):04d}-{int(month_str):02d}"
            except Exception:
                pass
        week_start_str = request.args.get("week_start") or request.args.get("date")

        try:
            cal_data = CalendarService.get_hierarchical_calendar(
                user=g.current_user,
                semester_id=semester_id,
                program_id=degree_id,
                degree_id=degree_id,
                course_ids=course_ids,
                room_id=room_id,
                faculty_code=faculty_code,
                my_courses_only=my_courses_only,
                view=view,
                month_str=month_str,
                week_start_str=week_start_str,
            )
            return jsonify(cal_data), 200
        except ValueError as ve:
            return jsonify(error="NOT_FOUND", message=str(ve)), 404
        except Exception as e:
            return jsonify(error="CALENDAR_ERROR", message=str(e)), 500

    # ── 6. RFC 5545 iCalendar (.ics) Export ────────────────────────────────────
    @blueprint.get("/calendar/export.ics")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def export_school_calendar_ics():
        """
        Exports the filtered calendar schedule as a valid RFC 5545 iCalendar (.ics) file.
        """
        semester_id = request.args.get("semester_id", type=int)
        degree_id = request.args.get("degree_id", type=int) or request.args.get("program_id", type=int)
        course_ids_str = request.args.get("course_ids")
        course_ids = None
        if course_ids_str:
            try:
                course_ids = [int(cid.strip()) for cid in course_ids_str.split(",") if cid.strip()]
            except ValueError:
                pass

        faculty_code = (request.args.get("faculty_code") or request.args.get("faculty") or "").strip() or None
        my_courses_only = request.args.get("my_courses_only", "").lower() in ("true", "1", "yes")
        try:
            ics_text = CalendarService.generate_ics_export(
                user=g.current_user,
                semester_id=semester_id,
                course_ids=course_ids,
                program_id=degree_id,
                faculty_code=faculty_code,
                my_courses_only=my_courses_only,
            )
            return Response(
                ics_text,
                mimetype="text/calendar",
                headers={
                    "Content-Disposition": 'attachment; filename="tuke_schedule.ics"',
                    "Content-Type": "text/calendar; charset=utf-8",
                },
            )
        except Exception as e:
            return jsonify(error="EXPORT_FAILED", message=str(e)), 500
