"""
backend/modules/academics/calendar_service.py
School-Wide Hierarchical Calendar Engine (Semester > Month > Week)
Expands recurring timetable slots onto real calendar dates, merges exam periods,
and exports RFC 5545 iCalendar (.ics) files.
"""
import calendar
from datetime import date, datetime, timedelta
from typing import List, Dict, Any, Optional

from sqlalchemy import or_, func
from modules.academics.models import (
    Semester, Course, CourseAllocation, TimetableSlot, Enrollment, StudentProfile, Program, Room, Department, School
)
from modules.exams.models import ExamSchedule

DAY_NAME_TO_INT = {
    "MON": 0,
    "TUE": 1,
    "WED": 2,
    "THU": 3,
    "FRI": 4,
    "SAT": 5,
    "SUN": 6,
}
INT_TO_DAY_NAME = {v: k for k, v in DAY_NAME_TO_INT.items()}


class CalendarService:

    @staticmethod
    def get_hierarchical_calendar(
        user,
        semester_id: Optional[int] = None,
        program_id: Optional[int] = None,
        degree_id: Optional[int] = None,
        course_ids: Optional[List[int]] = None,
        room_id: Optional[int] = None,
        faculty_code: Optional[str] = None,
        my_courses_only: bool = False,
        view: str = "semester",
        month_str: Optional[str] = None,
        week_start_str: Optional[str] = None,
        personal_role: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Builds the 3-level hierarchical calendar response.
        Levels:
          Level 1: Semester View (months list with total_classes, total_exams, is_exam_month)
          Level 2: Month View (events in that month)
          Level 3: Week View (events in that week)
        """
        # 1. Resolve Semester
        sem = None
        if semester_id:
            sem = Semester.query.get(semester_id)
        if not sem:
            sem = Semester.query.filter_by(is_active=True).first() or Semester.query.first()
        if not sem:
            raise ValueError("No active academic semester found")

        prog_id = program_id or degree_id
        fac_filter = (faculty_code or "").strip().upper() or None

        # 2. Build Course & Allocation Filtering
        selected_course_ids = set(course_ids or [])
        restrict_alloc_ids: Optional[List[int]] = None
        personal_program_name = None
        personal_study_year = None

        effective_role = (personal_role or "").upper()
        if not effective_role and my_courses_only and user:
            effective_role = (user.role.name if user.role else "").upper()

        if user and (my_courses_only or personal_role):
            if effective_role == "STUDENT":
                sp = getattr(user, "student_profile", None) or StudentProfile.query.filter_by(user_id=user.id).first()
                if sp:
                    if sp.program:
                        personal_program_name = f"{sp.program.name} ({sp.program.code})"
                    if sp.study_group:
                        personal_study_year = f"Group {sp.study_group}"
                    enrolled_alloc_ids = [
                        e.allocation_id
                        for e in Enrollment.query.join(CourseAllocation)
                        .filter(
                            Enrollment.student_id == sp.id,
                            Enrollment.status == "ENROLLED",
                            CourseAllocation.semester_id == sem.id,
                        )
                        .all()
                    ]
                    restrict_alloc_ids = enrolled_alloc_ids
                else:
                    restrict_alloc_ids = []
            elif effective_role == "LECTURER":
                lec_allocs = CourseAllocation.query.filter_by(
                    lecturer_id=user.id,
                    semester_id=sem.id,
                ).all()
                restrict_alloc_ids = [a.id for a in lec_allocs]
                personal_program_name = f"Teaching Schedule ({user.full_name})"
                personal_study_year = "Allocated Courses"

        # 3. Query allocations matching criteria
        if restrict_alloc_ids is not None and len(restrict_alloc_ids) == 0:
            matching_allocs = []
        else:
            alloc_q = CourseAllocation.query.filter(CourseAllocation.semester_id == sem.id)
            if restrict_alloc_ids is not None:
                alloc_q = alloc_q.filter(CourseAllocation.id.in_(restrict_alloc_ids))
            if selected_course_ids:
                alloc_q = alloc_q.filter(CourseAllocation.course_id.in_(selected_course_ids))
            if prog_id or fac_filter:
                alloc_q = alloc_q.join(Course)
                if prog_id:
                    alloc_q = alloc_q.filter(Course.program_id == prog_id)
                if fac_filter:
                    alloc_q = alloc_q.join(Department, Course.department_id == Department.id).join(
                        School, Department.school_id == School.id
                    ).filter(func.upper(School.code) == fac_filter)

            matching_allocs = alloc_q.all()
        matching_alloc_ids = [a.id for a in matching_allocs]

        # 4. Fetch Timetable Slots & Exam Schedules
        slots = []
        exams = []
        if matching_alloc_ids:
            slots_q = TimetableSlot.query.filter(TimetableSlot.allocation_id.in_(matching_alloc_ids))
            if room_id:
                slots_q = slots_q.filter(or_(TimetableSlot.room_id == room_id, TimetableSlot.room == str(room_id)))
            slots = slots_q.all()

            exams_q = ExamSchedule.query.filter(ExamSchedule.allocation_id.in_(matching_alloc_ids))
            if room_id:
                exams_q = exams_q.filter(or_(ExamSchedule.room_id == room_id, ExamSchedule.room == str(room_id)))
            exams = exams_q.all()

        # 5. Determine Semester Date Range & Exam Months
        start_date = sem.start_date or date(2026, 9, 15)
        end_date = sem.end_date or date(2027, 1, 31)
        first_monday = (
            start_date if start_date.weekday() == 0 else start_date + timedelta(days=(7 - start_date.weekday()))
        )

        # Fixed exam months rule: Jan/Feb for WT, May/Jun for ST
        is_wt = "WT" in (sem.code or "")
        exam_months = ["01", "02"] if is_wt else ["05", "06"]

        # Generate Months List between start_date and end_date
        semester_months = []
        cur_y = start_date.year
        cur_m = start_date.month
        end_y = end_date.year
        end_m = end_date.month

        # Month count loop
        while (cur_y < end_y) or (cur_y == end_y and cur_m <= end_m):
            ym_str = f"{cur_y:04d}-{cur_m:02d}"
            m_name = calendar.month_name[cur_m]
            is_exam_m = f"{cur_m:02d}" in exam_months

            semester_months.append({
                "year_month": ym_str,
                "year": cur_y,
                "month": cur_m,
                "label": f"{m_name} {cur_y}",
                "is_exam_month": is_exam_m,
                "is_exam_period": is_exam_m,
                "total_classes": 0,
                "total_exams": 0,
                "total_hours": 0.0,
            })

            cur_m += 1
            if cur_m > 12:
                cur_m = 1
                cur_y += 1

        months_lookup = {m["year_month"]: m for m in semester_months}

        # 6. Date Expansion Engine
        # Expand slots onto real calendar dates
        events = []
        cur_d = start_date
        one_day = timedelta(days=1)

        # Pre-group slots by weekday int (0..6)
        slots_by_wday = {}
        for s in slots:
            w_int = DAY_NAME_TO_INT.get(s.day_of_week)
            if w_int is not None:
                slots_by_wday.setdefault(w_int, []).append(s)

        # Pre-group exams by exact date iso
        exams_by_date = {}
        for e in exams:
            if e.exam_date:
                exams_by_date.setdefault(e.exam_date.isoformat(), []).append(e)

        # Determine filtering bounds based on view
        filter_start_date = start_date
        filter_end_date = end_date

        if view == "month" and not month_str and semester_months:
            month_str = semester_months[0]["year_month"]

        if view == "month" and month_str:
            try:
                parts = month_str.split("-")
                vy, vm = int(parts[0]), int(parts[1])
                _, last_day = calendar.monthrange(vy, vm)
                filter_start_date = max(start_date, date(vy, vm, 1))
                filter_end_date = min(end_date, date(vy, vm, last_day))
            except Exception:
                pass

        elif view == "week":
            if week_start_str:
                try:
                    ws_date = datetime.strptime(week_start_str, "%Y-%m-%d").date()
                    filter_start_date = ws_date
                    filter_end_date = ws_date + timedelta(days=6)
                except Exception:
                    pass
            else:
                week_start_str = first_monday.isoformat()
                filter_start_date = first_monday
                filter_end_date = first_monday + timedelta(days=6)

        while cur_d <= end_date:
            cur_iso = cur_d.isoformat()
            cur_ym = f"{cur_d.year:04d}-{cur_d.month:02d}"
            w_int = cur_d.weekday()
            wd_name = INT_TO_DAY_NAME.get(w_int, "MON")

            # Check if this date falls in the view window
            in_view = (filter_start_date <= cur_d <= filter_end_date)

            # A. Process Class Slots
            day_slots = slots_by_wday.get(w_int, [])
            for s in day_slots:
                alloc = s.allocation
                course = alloc.course if alloc else None
                prog = course.program if course else None

                # Calculate duration in hours
                dur_hours = 1.5
                try:
                    sh, sm = map(int, s.start_time.split(":"))
                    eh, em = map(int, s.end_time.split(":"))
                    dur_hours = round(((eh * 60 + em) - (sh * 60 + sm)) / 60.0, 1)
                except Exception:
                    pass

                # Update month summary
                if cur_ym in months_lookup:
                    months_lookup[cur_ym]["total_classes"] += 1
                    months_lookup[cur_ym]["total_hours"] += dur_hours

                if in_view:
                    dept = course.department if course else None
                    school = dept.school if dept else None
                    slot_room = s.to_dict().get("room") or {
                        "id": s.room_id,
                        "room_number": s.room,
                        "name": s.room,
                        "building": "Campus",
                        "room_type": "CLASSROOM",
                        "capacity": 40,
                        "facilities": [],
                    }
                    ev_payload = {
                        "id": f"slot-{s.id}-{cur_iso}",
                        "slot_id": s.id,
                        "date": cur_iso,
                        "day_of_week": wd_name,
                        "start_time": s.start_time,
                        "end_time": s.end_time,
                        "duration_hours": dur_hours,
                        "event_type": s.slot_type or "LECTURE",
                        "slot_type": s.slot_type or "LECTURE",
                        "course_id": course.id if course else None,
                        "course_code": course.code if course else "",
                        "course_title": course.title if course else "",
                        "course_type": course.course_type if course else "CORE",
                        "is_compulsory": bool(course.is_compulsory or course.course_type == "CORE") if course else True,
                        "is_open_elective": bool(course.is_open_elective) if course else False,
                        "credits": course.credits if course else 20,
                        "degree_id": prog.id if prog else None,
                        "degree_code": prog.code if prog else "",
                        "degree_name": prog.name if prog else "",
                        "faculty_code": school.code if school else "TUKE",
                        "faculty_name": school.name if school else "Technical University of Košice",
                        "lecturer_name": alloc.lecturer.full_name if (alloc and alloc.lecturer) else "Faculty",
                        "room_id": s.room_id,
                        "room_code": slot_room.get("room_code") or slot_room.get("room_number") or s.room,
                        "room_number": slot_room.get("room_number") or slot_room.get("room_code") or s.room,
                        "building": slot_room.get("building") or "Campus",
                        "room": slot_room,
                    }
                    if effective_role == "LECTURER" and alloc:
                        ev_payload["enrolled_count"] = sum(
                            1 for enr in (alloc.enrollments or []) if enr.status == "ENROLLED"
                        )
                    events.append(ev_payload)

            # B. Process Exams
            day_exams = exams_by_date.get(cur_iso, [])
            for e in day_exams:
                alloc = e.allocation
                course = alloc.course if alloc else None
                prog = course.program if course else None

                if cur_ym in months_lookup:
                    months_lookup[cur_ym]["total_exams"] += 1
                    months_lookup[cur_ym]["total_hours"] += 2.0

                if in_view:
                    dept = course.department if course else None
                    school = dept.school if dept else None
                    exam_room = e.to_dict().get("room") or {
                        "id": e.room_id,
                        "room_number": e.room,
                        "name": e.room,
                        "building": "Campus",
                        "room_type": "EXAM_HALL",
                        "capacity": 60,
                        "facilities": [],
                    }
                    ex_payload = {
                        "id": f"exam-{e.id}-{cur_iso}",
                        "exam_id": e.id,
                        "date": cur_iso,
                        "day_of_week": wd_name,
                        "start_time": e.start_time,
                        "end_time": e.end_time,
                        "duration_hours": 2.0,
                        "event_type": "EXAM",
                        "slot_type": "EXAM",
                        "course_id": course.id if course else None,
                        "course_code": course.code if course else "",
                        "course_title": course.title if course else "End Semester Examination",
                        "course_type": course.course_type if course else "EXAM",
                        "is_compulsory": bool(course.is_compulsory or course.course_type == "CORE") if course else True,
                        "is_open_elective": bool(course.is_open_elective) if course else False,
                        "credits": course.credits if course else 20,
                        "degree_id": prog.id if prog else None,
                        "degree_code": prog.code if prog else "",
                        "degree_name": prog.name if prog else "",
                        "faculty_code": school.code if school else "TUKE",
                        "faculty_name": school.name if school else "Technical University of Košice",
                        "lecturer_name": alloc.lecturer.full_name if (alloc and alloc.lecturer) else "Examination Board",
                        "room_id": e.room_id,
                        "room_code": exam_room.get("room_code") or exam_room.get("room_number") or e.room,
                        "room_number": exam_room.get("room_number") or exam_room.get("room_code") or e.room,
                        "building": exam_room.get("building") or "Campus",
                        "room": exam_room,
                    }
                    if effective_role == "LECTURER" and alloc:
                        ex_payload["enrolled_count"] = sum(
                            1 for enr in (alloc.enrollments or []) if enr.status == "ENROLLED"
                        )
                    events.append(ex_payload)

            cur_d += one_day

        # Sort events chronologically
        events.sort(key=lambda ev: (ev["date"], ev["start_time"]))

        # 7. Collect Metadata for Filter Controls
        if restrict_alloc_ids is not None:
            if len(restrict_alloc_ids) == 0:
                all_sem_courses = []
            else:
                all_sem_courses = (
                    Course.query.join(CourseAllocation)
                    .filter(
                        CourseAllocation.semester_id == sem.id,
                        CourseAllocation.id.in_(restrict_alloc_ids),
                    )
                    .order_by(Course.code.asc())
                    .all()
                )
        else:
            all_sem_courses = (
                Course.query.join(CourseAllocation)
                .filter(CourseAllocation.semester_id == sem.id)
                .order_by(Course.code.asc())
                .all()
            )
        seen_course_ids = set()
        available_courses = []
        for c in all_sem_courses:
            if c.id in seen_course_ids:
                continue
            seen_course_ids.add(c.id)
            c_fac = c.department.school.code if (c.department and c.department.school) else "TUKE"
            available_courses.append({
                "id": c.id,
                "code": c.code,
                "title": c.title,
                "credits": c.credits,
                "course_type": c.course_type,
                "is_compulsory": bool(c.is_compulsory or c.course_type == "CORE"),
                "is_open_elective": bool(c.is_open_elective),
                "degree_id": c.program_id,
                "degree_code": c.program.code if c.program else None,
                "faculty_code": c_fac,
            })

        all_degrees = Program.query.filter_by(is_archived=False).order_by(Program.code.asc()).all()
        available_degrees = [
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "level": p.level,
            }
            for p in all_degrees
        ]

        weeks = []
        if month_str:
            try:
                parts = month_str.split("-")
                vy, vm = int(parts[0]), int(parts[1])
                cal = calendar.Calendar(firstweekday=0)
                month_days = cal.monthdatescalendar(vy, vm)
                for w_idx, week_dates in enumerate(month_days, start=1):
                    w_start = week_dates[0]
                    w_end = week_dates[-1]
                    weeks.append({
                        "week_number": w_idx,
                        "week_start": w_start.isoformat(),
                        "week_end": w_end.isoformat(),
                        "label": f"Week {w_idx} ({w_start.strftime('%b %d')} - {w_end.strftime('%b %d')})"
                    })
            except Exception:
                pass

        has_sat = any(ev.get("day_of_week") == "SAT" for ev in events) or any(s.day_of_week == "SAT" for s in slots)
        days_list = ["MON", "TUE", "WED", "THU", "FRI"] + (["SAT"] if has_sat else [])

        return {
            "semester": {
                "id": sem.id,
                "code": sem.code,
                "start_date": start_date.isoformat(),
                "registration_locked": bool(sem.registration_locked),
                "first_teaching_monday": first_monday.isoformat(),
                "end_date": end_date.isoformat(),
                "exam_months": exam_months,
                "months": semester_months,
            },
            "program_name": personal_program_name,
            "study_year": personal_study_year,
            "months": semester_months,
            "weeks": weeks,
            "days": days_list,
            "grid": events,
            "view": view,
            "current_month": month_str or (semester_months[0]["year_month"] if semester_months else None),
            "current_week_start": week_start_str or first_monday.isoformat(),
            "events_count": len(events),
            "events": events,
            "available_courses": available_courses,
            "available_degrees": available_degrees,
        }

    @staticmethod
    def generate_ics_export(
        user,
        semester_id=None,
        course_ids=None,
        program_id=None,
        faculty_code=None,
        my_courses_only=False,
        personal_role=None,
    ) -> str:
        """
        Generates standard RFC 5545 iCalendar content for the filtered course schedules.
        """
        cal_data = CalendarService.get_hierarchical_calendar(
            user=user,
            semester_id=semester_id,
            program_id=program_id,
            course_ids=course_ids,
            faculty_code=faculty_code,
            my_courses_only=my_courses_only,
            personal_role=personal_role,
            view="semester",
        )

        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//TUKE MAIS//Academic Information System Calendar 2.0//EN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
            f"X-WR-CALNAME:TUKE Academic Schedule ({cal_data['semester']['code']})",
            "X-WR-TIMEZONE:Europe/Bratislava",
        ]

        now_str = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")

        for ev in cal_data["events"][:200]:  # Limit to 200 events for smooth export
            ev_date_str = ev["date"].replace("-", "")
            st_clean = ev["start_time"].replace(":", "")
            et_clean = ev["end_time"].replace(":", "")

            dtstart = f"{ev_date_str}T{st_clean}00"
            dtend = f"{ev_date_str}T{et_clean}00"

            room_info = ev["room"]
            loc_str = f"{room_info.get('name', 'Room')} ({room_info.get('building', 'Campus')} - {room_info.get('room_number', '')})"
            summary = f"[{ev['event_type']}] {ev['course_code']} - {ev['course_title']}"
            desc = f"Lecturer: {ev['lecturer_name']}\\nDegree: {ev['degree_code']}\\nCredits: {ev.get('credits', 20)} ECTS"

            lines.extend([
                "BEGIN:VEVENT",
                f"UID:{ev['id']}@mais.tuke.sk",
                f"DTSTAMP:{now_str}",
                f"DTSTART:{dtstart}",
                f"DTEND:{dtend}",
                f"SUMMARY:{summary}",
                f"LOCATION:{loc_str}",
                f"DESCRIPTION:{desc}",
                "STATUS:CONFIRMED",
                "END:VEVENT",
            ])

        lines.append("END:VCALENDAR")
        return "\r\n".join(lines) + "\r\n"
