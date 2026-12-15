"""
Academics Portal Directory & Timetable Routes.
Supports 4 timetable modes (Student, Room, Teacher, Course) with JSON and .ics iCal export,
room directory with equipment filters, course directory with WT/ST filters, and 4-semester curriculum.
"""
from datetime import datetime, date, timedelta
from flask import request, jsonify, g, Response
from core.database import db
from core.limiter import limiter
from core.security import require_auth, public_endpoint
from modules.academics.models import (
    CourseAllocation, Course, Semester, TimetableSlot, Room, Enrollment,
    StudentProfile, LecturerProfile, Program, Department
)
from modules.academics.calendar_service import CalendarService
from modules.academics.services import SemesterService
from modules.exams.models import ExamSchedule
from modules.iam.models import User


def register_portal_routes(blueprint):

    @blueprint.get("/portal/timetable")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def get_portal_timetable():
        mode = (request.args.get("mode") or "student").lower().strip()
        identifier = (request.args.get("identifier") or "").strip()
        view = (request.args.get("view") or "week").lower().strip()
        fmt = (request.args.get("format") or "json").lower().strip()
        period = (request.args.get("period") or request.args.get("semester") or "").strip()
        semester_id_arg = request.args.get("semester_id", type=int)
        faculty_arg = (request.args.get("faculty") or request.args.get("faculty_code") or "").strip().upper()

        target_sem = None
        if period.upper() != "ALL":
            if semester_id_arg:
                target_sem = Semester.query.get(semester_id_arg)
            elif period:
                target_sem = Semester.query.filter_by(code=period).first()
            else:
                target_sem = Semester.query.filter_by(is_active=True).first()

        alloc_ids = set()
        slots_query = TimetableSlot.query
        exams_query = ExamSchedule.query
        if target_sem:
            sem_alloc_ids = [a.id for a in CourseAllocation.query.filter_by(semester_id=target_sem.id).all()]
            if sem_alloc_ids:
                slots_query = slots_query.filter(TimetableSlot.allocation_id.in_(sem_alloc_ids))
                exams_query = exams_query.filter(ExamSchedule.allocation_id.in_(sem_alloc_ids))
            else:
                slots_query = slots_query.filter(False)
                exams_query = exams_query.filter(False)

        if mode == "student":
            if g.current_role == "ID_ADMIN":
                return jsonify(error="UNAUTHORIZED_ROLE_ACCESS", message="ID Admins cannot access personal student timetables."), 403

            student = None
            if identifier:
                student = StudentProfile.query.filter(
                    (StudentProfile.roll_number == identifier) | (StudentProfile.user_id == identifier)
                ).first()
                if g.current_role == "STUDENT":
                    if not student or student.user_id != g.current_user_id:
                        return jsonify(error="UNAUTHORIZED_SCOPE_ACCESS", message="Students can only view their own timetable."), 403
            if not student and g.current_role == "STUDENT":
                student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()

            if student:
                alloc_ids = {e.allocation_id for e in student.enrollments if e.status == "ENROLLED"}
                slots_query = slots_query.filter(TimetableSlot.allocation_id.in_(alloc_ids)) if alloc_ids else slots_query.filter(False)
                exams_query = exams_query.filter(ExamSchedule.allocation_id.in_(alloc_ids)) if alloc_ids else exams_query.filter(False)
            else:
                slots_query = slots_query.filter(False)
                exams_query = exams_query.filter(False)

        elif mode == "room":
            if identifier:
                room_obj = Room.query.filter(
                    (Room.room_code == identifier) | (Room.room_number == identifier)
                ).first()
                if room_obj:
                    slots_query = slots_query.filter((TimetableSlot.room_id == room_obj.id) | (TimetableSlot.room == room_obj.room_code))
                    exams_query = exams_query.filter(
                        (ExamSchedule.room_id == room_obj.id)
                        | (ExamSchedule.room == room_obj.room_code)
                        | (ExamSchedule.room == room_obj.room_number)
                    )
                else:
                    slots_query = slots_query.filter(TimetableSlot.room == identifier)
                    exams_query = exams_query.filter(ExamSchedule.room == identifier)
            else:
                # Default first room
                first_room = Room.query.first()
                if first_room:
                    slots_query = slots_query.filter((TimetableSlot.room_id == first_room.id) | (TimetableSlot.room == first_room.room_code))
                    exams_query = exams_query.filter(
                        (ExamSchedule.room_id == first_room.id)
                        | (ExamSchedule.room == first_room.room_code)
                        | (ExamSchedule.room == first_room.room_number)
                    )

        elif mode == "teacher":
            lect_user_id = None
            if identifier:
                lect = LecturerProfile.query.filter(
                    (LecturerProfile.staff_code == identifier) | (LecturerProfile.user_id == identifier)
                ).first()
                if lect:
                    lect_user_id = lect.user_id
            if not lect_user_id and g.current_role == "LECTURER":
                lect_user_id = g.current_user_id

            if lect_user_id:
                allocs = CourseAllocation.query.filter_by(lecturer_id=lect_user_id).all()
                alloc_ids = {a.id for a in allocs}
                slots_query = slots_query.filter(TimetableSlot.allocation_id.in_(alloc_ids)) if alloc_ids else slots_query.filter(False)
                exams_query = exams_query.filter(ExamSchedule.allocation_id.in_(alloc_ids)) if alloc_ids else exams_query.filter(False)
            else:
                slots_query = slots_query.filter(False)
                exams_query = exams_query.filter(False)

        elif mode == "course":
            if identifier:
                course = Course.query.filter((Course.code == identifier) | (Course.id == identifier)).first()
                if course:
                    allocs = CourseAllocation.query.filter_by(course_id=course.id).all()
                    alloc_ids = {a.id for a in allocs}
                    slots_query = slots_query.filter(TimetableSlot.allocation_id.in_(alloc_ids)) if alloc_ids else slots_query.filter(False)
                    exams_query = exams_query.filter(ExamSchedule.allocation_id.in_(alloc_ids)) if alloc_ids else exams_query.filter(False)
                else:
                    slots_query = slots_query.filter(False)
                    exams_query = exams_query.filter(False)

        raw_slots = slots_query.all()
        slots_data = []
        for s in raw_slots:
            d = s.to_dict()
            alloc = s.allocation
            lect_u = None
            if alloc and alloc.course:
                d["course_code"] = alloc.course.code
                d["course_title"] = alloc.course.title
                d["credits"] = alloc.course.credits
                d["course_type"] = alloc.course.course_type
                d["is_compulsory"] = bool(alloc.course.is_compulsory or alloc.course.course_type == "CORE")
                d["is_open_elective"] = bool(alloc.course.is_open_elective)
                d["faculty_code"] = alloc.course.department.school.code if (alloc.course.department and alloc.course.department.school) else "TUKE"
                d["semester_code"] = alloc.semester.code if alloc.semester else None
                lect_u = User.query.get(alloc.lecturer_id) if alloc.lecturer_id else None
            d["lecturer_name"] = lect_u.full_name if lect_u else None
            if faculty_arg and d.get("faculty_code", "").upper() != faculty_arg:
                continue
            slots_data.append(d)

        raw_exams = exams_query.all()
        exams_data = []
        for e in raw_exams:
            ed = e.to_dict()
            alloc = CourseAllocation.query.get(e.allocation_id)
            if alloc and alloc.course:
                ed["course_code"] = alloc.course.code
                ed["course_title"] = alloc.course.title
                ed["course_type"] = alloc.course.course_type
                ed["is_compulsory"] = bool(alloc.course.is_compulsory or alloc.course.course_type == "CORE")
                ed["faculty_code"] = alloc.course.department.school.code if (alloc.course.department and alloc.course.department.school) else "TUKE"
                if faculty_arg and ed["faculty_code"].upper() != faculty_arg:
                    continue
            exams_data.append(ed)

        # ics Export Format
        if fmt == "ics":
            day_map = {"MON": "MO", "TUE": "TU", "WED": "WE", "THU": "TH", "FRI": "FR", "SAT": "SA"}
            lines = [
                "BEGIN:VCALENDAR",
                "VERSION:2.0",
                "PRODID:-//TUKE//MAIS Timetable 2026//EN",
                "CALSCALE:GREGORIAN",
                "METHOD:PUBLISH",
            ]
            now_str = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
            for idx, s in enumerate(slots_data):
                dow = day_map.get(s.get("day_of_week", "MON"), "MO")
                s_time = s.get("start_time", "09:00").replace(":", "") + "00"
                e_time = s.get("end_time", "10:30").replace(":", "") + "00"
                lines.extend([
                    "BEGIN:VEVENT",
                    f"UID:mais-slot-{s.get('id', idx)}-{now_str}@tuke.sk",
                    f"DTSTAMP:{now_str}",
                    f"DTSTART:20260901T{s_time}",
                    f"DTEND:20260901T{e_time}",
                    f"RRULE:FREQ=WEEKLY;BYDAY={dow};UNTIL=20270630T235959Z",
                    f"SUMMARY:{s.get('course_code')} - {s.get('course_title', '')} ({s.get('slot_type')})",
                    f"LOCATION:{s.get('room')}",
                    f"DESCRIPTION:Lecturer: {s.get('lecturer_name', 'Faculty')}",
                    "END:VEVENT",
                ])

            for idx, e in enumerate(exams_data):
                ex_date = (e.get("exam_date") or "2027-01-15").replace("-", "")
                s_time = (e.get("start_time") or "09:00").replace(":", "") + "00"
                e_time = (e.get("end_time") or "11:00").replace(":", "") + "00"
                lines.extend([
                    "BEGIN:VEVENT",
                    f"UID:mais-exam-{e.get('id', idx)}-{now_str}@tuke.sk",
                    f"DTSTAMP:{now_str}",
                    f"DTSTART:{ex_date}T{s_time}",
                    f"DTEND:{ex_date}T{e_time}",
                    f"SUMMARY:EXAM: {e.get('course_code')} - {e.get('course_title', '')}",
                    f"LOCATION:{e.get('room')}",
                    "END:VEVENT",
                ])

            lines.append("END:VCALENDAR")
            ics_text = "\r\n".join(lines) + "\r\n"
            return Response(
                ics_text,
                mimetype="text/calendar",
                headers={"Content-Disposition": f'attachment; filename="timetable_{identifier or mode}.ics"'}
            )

        return jsonify(
            mode=mode,
            identifier=identifier,
            view=view,
            slots=slots_data,
            exams=exams_data
        ), 200

    @blueprint.get("/portal/rooms")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def portal_rooms_browser():
        building = request.args.get("building")
        room_type = request.args.get("room_type")
        min_cap = request.args.get("min_capacity")
        equipment_filter = request.args.get("equipment")

        query = Room.query
        if building:
            query = query.filter(Room.building.ilike(f"%{building}%"))
        if room_type:
            query = query.filter(Room.room_type == room_type)
        if min_cap:
            try:
                query = query.filter(Room.capacity >= int(min_cap))
            except ValueError:
                pass
        if equipment_filter:
            query = query.filter(Room.equipment_json.ilike(f"%{equipment_filter}%"))

        rooms = query.order_by(Room.building.asc(), Room.room_code.asc()).all()
        return jsonify(rooms=[r.to_dict() for r in rooms]), 200

    @blueprint.get("/portal/courses")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def portal_courses_browser():
        search = (request.args.get("search") or "").strip()
        term = request.args.get("term")
        academic_year = request.args.get("academic_year")
        course_type = request.args.get("course_type")
        department_id = request.args.get("department_id")

        query = Course.query.filter(Course.is_archived == False)
        if search:
            query = query.filter(
                (Course.code.ilike(f"%{search}%")) |
                (Course.title.ilike(f"%{search}%")) |
                (Course.abbreviation.ilike(f"%{search}%"))
            )
        if term:
            query = query.filter(Course.term == term.upper())
        if academic_year:
            query = query.filter(Course.academic_year == academic_year)
        if course_type:
            query = query.filter(Course.course_type == course_type.upper())
        is_oe = request.args.get("is_open_elective")
        if is_oe is not None:
            query = query.filter(Course.is_open_elective == (is_oe.lower() in ("true", "1", "yes")))
        if department_id:
            try:
                query = query.filter(Course.department_id == int(department_id))
            except ValueError:
                pass

        courses = query.order_by(Course.code.asc()).all()
        return jsonify(courses=[c.to_dict() for c in courses]), 200

    @blueprint.get("/portal/programmes")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"])
    def portal_programmes_browser():
        programs = Program.query.order_by(Program.name.asc()).all()
        results = []
        for p in programs:
            p_dict = p.to_dict()
            all_courses = Course.query.filter_by(program_id=p.id, is_archived=False).all()
            # Group into 4 semesters (Year 1: Sem 1 WT, Sem 2 ST; Year 2: Sem 3 WT, Sem 4 ST)
            curriculum = {
                "Year 1 - Semester 1 (Winter)": [c.to_dict() for c in all_courses if c.academic_year == "2026/2027" and c.term == "WT"],
                "Year 1 - Semester 2 (Summer)": [c.to_dict() for c in all_courses if c.academic_year == "2026/2027" and c.term == "ST"],
                "Year 2 - Semester 3 (Winter)": [c.to_dict() for c in all_courses if c.academic_year == "2027/2028" and c.term == "WT"],
                "Year 2 - Semester 4 (Summer)": [c.to_dict() for c in all_courses if c.academic_year == "2027/2028" and c.term == "ST"],
            }
            p_dict["curriculum"] = curriculum
            p_dict["total_credits"] = 200
            p_dict["degree_duration_years"] = 2
            p_dict["total_semesters"] = 4
            results.append(p_dict)

        return jsonify(programmes=results), 200

    # ── Public Campus Directory Endpoints (Zero Student PII, Unauthenticated) ─
    @blueprint.get("/public/semesters")
    @public_endpoint
    @limiter.limit("60 per minute")
    def public_semesters_directory():
        return jsonify(semesters=SemesterService.list_semesters()), 200

    @blueprint.get("/public/programs")
    @public_endpoint
    @limiter.limit("60 per minute")
    def public_programs_directory():
        programs = Program.query.filter_by(is_archived=False).order_by(Program.name.asc()).all()
        results = []
        for p in programs:
            p_dict = p.to_dict()
            all_courses = Course.query.filter_by(program_id=p.id, is_archived=False).all()
            curriculum = {
                "Year 1 - Semester 1 (Winter)": [c.to_dict() for c in all_courses if c.academic_year == "2026/2027" and c.term == "WT"],
                "Year 1 - Semester 2 (Summer)": [c.to_dict() for c in all_courses if c.academic_year == "2026/2027" and c.term == "ST"],
                "Year 2 - Semester 3 (Winter)": [c.to_dict() for c in all_courses if c.academic_year == "2027/2028" and c.term == "WT"],
                "Year 2 - Semester 4 (Summer)": [c.to_dict() for c in all_courses if c.academic_year == "2027/2028" and c.term == "ST"],
            }
            p_dict["curriculum"] = curriculum
            p_dict["total_credits"] = 200
            p_dict["degree_duration_years"] = 2
            p_dict["total_semesters"] = 4
            results.append(p_dict)
        return jsonify(programmes=results, programs=results), 200

    @blueprint.get("/public/courses")
    @public_endpoint
    @limiter.limit("60 per minute")
    def public_courses_directory():
        search = (request.args.get("search") or request.args.get("q") or "").strip()
        term = request.args.get("term")
        academic_year = request.args.get("academic_year")
        course_type = request.args.get("course_type")
        department_id = request.args.get("department_id")
        program_id = request.args.get("program_id") or request.args.get("degree_id")

        query = Course.query.filter(Course.is_archived == False)
        if search:
            query = query.filter(
                (Course.code.ilike(f"%{search}%")) |
                (Course.title.ilike(f"%{search}%")) |
                (Course.abbreviation.ilike(f"%{search}%")) |
                (Course.default_room_number.ilike(f"%{search}%"))
            )
        if term:
            query = query.filter(Course.term == term.upper())
        if academic_year:
            query = query.filter(Course.academic_year == academic_year)
        if course_type:
            query = query.filter(Course.course_type == course_type.upper())
        is_oe = request.args.get("is_open_elective")
        if is_oe is not None:
            query = query.filter(Course.is_open_elective == (is_oe.lower() in ("true", "1", "yes")))
        if department_id:
            try:
                query = query.filter(Course.department_id == int(department_id))
            except ValueError:
                pass
        if program_id:
            try:
                query = query.filter(Course.program_id == int(program_id))
            except ValueError:
                pass

        courses = query.order_by(Course.code.asc()).all()
        return jsonify(courses=[c.to_dict() for c in courses]), 200

    @blueprint.get("/public/rooms")
    @public_endpoint
    @limiter.limit("60 per minute")
    def public_rooms_directory():
        building = request.args.get("building")
        room_type = request.args.get("room_type")
        min_cap = request.args.get("min_capacity")
        equipment_filter = request.args.get("equipment")

        query = Room.query
        if building:
            query = query.filter(Room.building.ilike(f"%{building}%"))
        if room_type:
            query = query.filter(Room.room_type == room_type)
        if min_cap:
            try:
                query = query.filter(Room.capacity >= int(min_cap))
            except ValueError:
                pass
        if equipment_filter:
            query = query.filter(Room.equipment_json.ilike(f"%{equipment_filter}%"))

        rooms = query.order_by(Room.building.asc(), Room.room_code.asc()).all()
        return jsonify(rooms=[r.to_dict() for r in rooms]), 200

    def _parse_calendar_params():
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
        view = request.args.get("view", default="semester").lower()
        month_str = request.args.get("month")
        year_str = request.args.get("year")
        if year_str and month_str and "-" not in str(month_str):
            try:
                month_str = f"{int(year_str):04d}-{int(month_str):02d}"
            except Exception:
                pass
        week_start_str = request.args.get("week_start") or request.args.get("date")
        faculty_code = (request.args.get("faculty_code") or request.args.get("faculty") or "").strip() or None
        return semester_id, degree_id, course_ids, room_id, view, month_str, week_start_str, faculty_code

    @blueprint.get("/public/calendar")
    @public_endpoint
    @limiter.limit("60 per minute")
    def public_school_calendar():
        semester_id, degree_id, course_ids, room_id, view, month_str, week_start_str, faculty_code = _parse_calendar_params()
        try:
            cal_data = CalendarService.get_hierarchical_calendar(
                user=None,
                semester_id=semester_id,
                program_id=degree_id,
                degree_id=degree_id,
                course_ids=course_ids,
                room_id=room_id,
                faculty_code=faculty_code,
                my_courses_only=False,
                view=view,
                month_str=month_str,
                week_start_str=week_start_str,
            )
            return jsonify(cal_data), 200
        except ValueError as ve:
            return jsonify(error="NOT_FOUND", message=str(ve)), 404
        except Exception as e:
            return jsonify(error="CALENDAR_ERROR", message=str(e)), 500

    @blueprint.get("/public/calendar/export.ics")
    @public_endpoint
    @limiter.limit("60 per minute")
    def export_public_calendar_ics():
        semester_id, degree_id, course_ids, _, _, _, _, faculty_code = _parse_calendar_params()
        try:
            ics_text = CalendarService.generate_ics_export(
                user=None,
                semester_id=semester_id,
                course_ids=course_ids,
                program_id=degree_id,
                faculty_code=faculty_code,
                my_courses_only=False,
            )
            return Response(
                ics_text,
                mimetype="text/calendar",
                headers={
                    "Content-Disposition": 'attachment; filename="tuke_public_schedule.ics"',
                    "Content-Type": "text/calendar; charset=utf-8",
                },
            )
        except Exception as e:
            return jsonify(error="EXPORT_FAILED", message=str(e)), 500

    @blueprint.get("/public/timetable")
    @public_endpoint
    @limiter.limit("60 per minute")
    def public_timetable_directory():
        """
        Unauthenticated Campus Directory timetable lookup by room, course, or teacher.
        Student personal timetable lookups are explicitly blocked on the public endpoint (zero PII).
        """
        mode = (request.args.get("mode") or "course").lower().strip()
        if mode == "student":
            return jsonify(error="FORBIDDEN", message="Personal student timetables require authenticated sign-in."), 403

        identifier = (request.args.get("identifier") or "").strip()
        view = (request.args.get("view") or "week").lower().strip()
        fmt = (request.args.get("format") or "json").lower().strip()
        period = (request.args.get("period") or request.args.get("semester") or "").strip()
        semester_id_arg = request.args.get("semester_id", type=int)
        faculty_arg = (request.args.get("faculty") or request.args.get("faculty_code") or "").strip().upper()

        target_sem = None
        if period.upper() != "ALL":
            if semester_id_arg:
                target_sem = Semester.query.get(semester_id_arg)
            elif period:
                target_sem = Semester.query.filter_by(code=period).first()
            else:
                target_sem = Semester.query.filter_by(is_active=True).first()

        slots_query = TimetableSlot.query
        exams_query = ExamSchedule.query
        if target_sem:
            sem_alloc_ids = [a.id for a in CourseAllocation.query.filter_by(semester_id=target_sem.id).all()]
            if sem_alloc_ids:
                slots_query = slots_query.filter(TimetableSlot.allocation_id.in_(sem_alloc_ids))
                exams_query = exams_query.filter(ExamSchedule.allocation_id.in_(sem_alloc_ids))
            else:
                slots_query = slots_query.filter(False)
                exams_query = exams_query.filter(False)

        if mode == "room":
            if identifier:
                room_obj = Room.query.filter(
                    (Room.room_code == identifier) | (Room.room_number == identifier)
                ).first()
                if room_obj:
                    slots_query = slots_query.filter((TimetableSlot.room_id == room_obj.id) | (TimetableSlot.room == room_obj.room_code))
                    exams_query = exams_query.filter(
                        (ExamSchedule.room_id == room_obj.id)
                        | (ExamSchedule.room == room_obj.room_code)
                        | (ExamSchedule.room == room_obj.room_number)
                    )
                else:
                    slots_query = slots_query.filter(TimetableSlot.room == identifier)
                    exams_query = exams_query.filter(ExamSchedule.room == identifier)
            else:
                first_room = Room.query.first()
                if first_room:
                    slots_query = slots_query.filter((TimetableSlot.room_id == first_room.id) | (TimetableSlot.room == first_room.room_code))
                    exams_query = exams_query.filter(
                        (ExamSchedule.room_id == first_room.id)
                        | (ExamSchedule.room == first_room.room_code)
                        | (ExamSchedule.room == first_room.room_number)
                    )
        elif mode == "teacher":
            lect_user_id = None
            if identifier:
                lect = LecturerProfile.query.filter(
                    (LecturerProfile.staff_code == identifier) | (LecturerProfile.user_id == identifier)
                ).first()
                if lect:
                    lect_user_id = lect.user_id
            if lect_user_id:
                alloc_ids = {a.id for a in CourseAllocation.query.filter_by(lecturer_id=lect_user_id).all()}
                slots_query = slots_query.filter(TimetableSlot.allocation_id.in_(alloc_ids)) if alloc_ids else slots_query.filter(False)
                exams_query = exams_query.filter(ExamSchedule.allocation_id.in_(alloc_ids)) if alloc_ids else exams_query.filter(False)
            else:
                slots_query = slots_query.filter(False)
                exams_query = exams_query.filter(False)
        elif mode == "course":
            if identifier:
                course = Course.query.filter((Course.code == identifier) | (Course.id == identifier)).first()
                if course:
                    alloc_ids = {a.id for a in CourseAllocation.query.filter_by(course_id=course.id).all()}
                    slots_query = slots_query.filter(TimetableSlot.allocation_id.in_(alloc_ids)) if alloc_ids else slots_query.filter(False)
                    exams_query = exams_query.filter(ExamSchedule.allocation_id.in_(alloc_ids)) if alloc_ids else exams_query.filter(False)
                else:
                    slots_query = slots_query.filter(False)
                    exams_query = exams_query.filter(False)

        raw_slots = slots_query.limit(200).all()
        slots_data = []
        for s in raw_slots:
            d = s.to_dict()
            alloc = s.allocation
            lect_u = None
            if alloc and alloc.course:
                d["course_code"] = alloc.course.code
                d["course_title"] = alloc.course.title
                d["credits"] = alloc.course.credits
                d["course_type"] = alloc.course.course_type
                d["is_compulsory"] = bool(alloc.course.is_compulsory or alloc.course.course_type == "CORE")
                d["is_open_elective"] = bool(alloc.course.is_open_elective)
                d["faculty_code"] = alloc.course.department.school.code if (alloc.course.department and alloc.course.department.school) else "TUKE"
                d["semester_code"] = alloc.semester.code if alloc.semester else None
                lect_u = User.query.get(alloc.lecturer_id) if alloc.lecturer_id else None
            d["lecturer_name"] = lect_u.full_name if lect_u else None
            if faculty_arg and d.get("faculty_code", "").upper() != faculty_arg:
                continue
            slots_data.append(d)

        raw_exams = exams_query.limit(100).all()
        exams_data = []
        for e in raw_exams:
            ed = e.to_dict()
            alloc = CourseAllocation.query.get(e.allocation_id)
            if alloc and alloc.course:
                ed["course_code"] = alloc.course.code
                ed["course_title"] = alloc.course.title
                ed["course_type"] = alloc.course.course_type
                ed["is_compulsory"] = bool(alloc.course.is_compulsory or alloc.course.course_type == "CORE")
                ed["faculty_code"] = alloc.course.department.school.code if (alloc.course.department and alloc.course.department.school) else "TUKE"
                if faculty_arg and ed["faculty_code"].upper() != faculty_arg:
                    continue
            exams_data.append(ed)

        if fmt == "ics":
            day_map = {"MON": "MO", "TUE": "TU", "WED": "WE", "THU": "TH", "FRI": "FR", "SAT": "SA"}
            lines = [
                "BEGIN:VCALENDAR",
                "VERSION:2.0",
                "PRODID:-//TUKE//MAIS Public Timetable 2026//EN",
                "CALSCALE:GREGORIAN",
                "METHOD:PUBLISH",
            ]
            now_str = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
            for idx, s in enumerate(slots_data):
                dow = day_map.get(s.get("day_of_week", "MON"), "MO")
                s_time = s.get("start_time", "09:00").replace(":", "") + "00"
                e_time = s.get("end_time", "10:30").replace(":", "") + "00"
                lines.extend([
                    "BEGIN:VEVENT",
                    f"UID:mais-pub-slot-{s.get('id', idx)}-{now_str}@tuke.sk",
                    f"DTSTAMP:{now_str}",
                    f"DTSTART:20260901T{s_time}",
                    f"DTEND:20260901T{e_time}",
                    f"RRULE:FREQ=WEEKLY;BYDAY={dow};UNTIL=20270630T235959Z",
                    f"SUMMARY:{s.get('course_code')} - {s.get('course_title', '')} ({s.get('slot_type')})",
                    f"LOCATION:{s.get('classroom') or ''}",
                    "END:VEVENT",
                ])
            lines.append("END:VCALENDAR")
            return Response(
                "\r\n".join(lines) + "\r\n",
                mimetype="text/calendar",
                headers={"Content-Disposition": f'attachment; filename="public_timetable_{mode}.ics"'}
            )

        return jsonify(mode=mode, identifier=identifier, view=view, slots=slots_data, exams=exams_data), 200

    # ── Personalized Student & Lecturer Calendars ─────────────────────────────
    @blueprint.get("/student/calendar")
    @require_auth(roles=["STUDENT"])
    def get_student_personal_calendar():
        semester_id, degree_id, course_ids, room_id, view, month_str, week_start_str, faculty_code = _parse_calendar_params()
        try:
            cal_data = CalendarService.get_hierarchical_calendar(
                user=g.current_user,
                semester_id=semester_id,
                program_id=degree_id,
                degree_id=degree_id,
                course_ids=course_ids,
                room_id=room_id,
                faculty_code=faculty_code,
                my_courses_only=True,
                personal_role="STUDENT",
                view=view,
                month_str=month_str,
                week_start_str=week_start_str,
            )
            return jsonify(cal_data), 200
        except ValueError as ve:
            return jsonify(error="NOT_FOUND", message=str(ve)), 404
        except Exception as e:
            return jsonify(error="CALENDAR_ERROR", message=str(e)), 500

    @blueprint.get("/student/calendar/export.ics")
    @require_auth(roles=["STUDENT"])
    def export_student_calendar_ics():
        semester_id, degree_id, course_ids, _, _, _, _, faculty_code = _parse_calendar_params()
        try:
            ics_text = CalendarService.generate_ics_export(
                user=g.current_user,
                semester_id=semester_id,
                course_ids=course_ids,
                program_id=degree_id,
                faculty_code=faculty_code,
                my_courses_only=True,
                personal_role="STUDENT",
            )
            return Response(
                ics_text,
                mimetype="text/calendar",
                headers={
                    "Content-Disposition": 'attachment; filename="my_student_schedule.ics"',
                    "Content-Type": "text/calendar; charset=utf-8",
                },
            )
        except Exception as e:
            return jsonify(error="EXPORT_FAILED", message=str(e)), 500

    @blueprint.get("/lecturer/calendar")
    @require_auth(roles=["LECTURER"])
    def get_lecturer_personal_calendar():
        semester_id, degree_id, course_ids, room_id, view, month_str, week_start_str, faculty_code = _parse_calendar_params()
        try:
            cal_data = CalendarService.get_hierarchical_calendar(
                user=g.current_user,
                semester_id=semester_id,
                program_id=degree_id,
                degree_id=degree_id,
                course_ids=course_ids,
                room_id=room_id,
                faculty_code=faculty_code,
                my_courses_only=True,
                personal_role="LECTURER",
                view=view,
                month_str=month_str,
                week_start_str=week_start_str,
            )
            return jsonify(cal_data), 200
        except ValueError as ve:
            return jsonify(error="NOT_FOUND", message=str(ve)), 404
        except Exception as e:
            return jsonify(error="CALENDAR_ERROR", message=str(e)), 500

    @blueprint.get("/lecturer/calendar/export.ics")
    @require_auth(roles=["LECTURER"])
    def export_lecturer_calendar_ics():
        semester_id, degree_id, course_ids, _, _, _, _, faculty_code = _parse_calendar_params()
        try:
            ics_text = CalendarService.generate_ics_export(
                user=g.current_user,
                semester_id=semester_id,
                course_ids=course_ids,
                program_id=degree_id,
                faculty_code=faculty_code,
                my_courses_only=True,
                personal_role="LECTURER",
            )
            return Response(
                ics_text,
                mimetype="text/calendar",
                headers={
                    "Content-Disposition": 'attachment; filename="my_teaching_schedule.ics"',
                    "Content-Type": "text/calendar; charset=utf-8",
                },
            )
        except Exception as e:
            return jsonify(error="EXPORT_FAILED", message=str(e)), 500
