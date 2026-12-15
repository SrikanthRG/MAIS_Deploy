"""
backend/modules/academics/scheduler_service.py
Dedicated Visual-Occupancy Class Scheduler & Auto-Free Recommender Service.
Enforces strict 4-tier conflict prevention via a single authoritative evaluator:
1. Room Overlap Conflict (ROOM_CONFLICT) across ALL faculties & exams
2. Room Capacity Insufficient (CAPACITY_INSUFFICIENT)
3. Lecturer Overlap Conflict (LECTURER_CONFLICT) across ALL faculties
4. Student Group Overlap Conflict (STUDENT_GROUP_CONFLICT) within same semester
"""
import logging
from datetime import date, datetime
from typing import List, Dict, Any, Optional, Tuple

from sqlalchemy import or_
from core.database import db
from core.audit import record_audit
from modules.academics.models import (
    Room, Course, CourseAllocation, TimetableSlot, Enrollment,
    StudentProfile, Semester, School, Department
)
from modules.exams.models import ExamSchedule

logger = logging.getLogger("academics.scheduler")

STANDARDIZED_TIME_BLOCKS = [
    ("08:00", "09:30"),
    ("09:45", "11:15"),
    ("11:30", "13:00"),
    ("13:30", "15:00"),
    ("15:15", "16:45"),
    ("17:00", "18:30"),
]

DAYS_OF_WEEK = ["MON", "TUE", "WED", "THU", "FRI", "SAT"]
WEEKDAY_LIST = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def _normalize_time(t: str) -> str:
    """Normalizes time strings like '8:00' or '08:00:00' to zero-padded 'HH:MM'."""
    if t is None:
        return "00:00"
    s = str(t).strip()
    parts = s.split(":")
    if len(parts) >= 2:
        try:
            hh = int(parts[0])
            mm = int(parts[1])
            return f"{hh:02d}:{mm:02d}"
        except ValueError:
            pass
    return s


def _to_minutes(t: str) -> int:
    """Converts 'HH:MM' (or 'H:MM') into integer minutes since midnight."""
    norm = _normalize_time(t)
    parts = norm.split(":")
    if len(parts) >= 2:
        try:
            return int(parts[0]) * 60 + int(parts[1])
        except ValueError:
            return 0
    return 0


def _overlaps(s1: str, e1: str, s2: str, e2: str) -> bool:
    """Returns True if time interval [s1, e1) overlaps [s2, e2) using integer minutes."""
    return _to_minutes(s1) < _to_minutes(e2) and _to_minutes(e1) > _to_minutes(s2)


def _parse_specific_date(specific_date: Any) -> Optional[date]:
    if not specific_date:
        return None
    if isinstance(specific_date, datetime):
        return specific_date.date()
    if isinstance(specific_date, date):
        return specific_date
    try:
        return datetime.strptime(str(specific_date).strip()[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def _date_to_day_code(d: date) -> str:
    return WEEKDAY_LIST[d.weekday()]


def _room_matches(room: Room, slot_room_id: Optional[int], slot_room_str: Optional[str]) -> bool:
    if slot_room_id is not None and slot_room_id == room.id:
        return True
    if slot_room_str:
        sr = str(slot_room_str).strip()
        if sr and sr in {room.room_code, room.room_number}:
            return True
    return False


def _resolve_faculty_info(course: Optional[Course], room: Optional[Room] = None) -> Tuple[str, str, Optional[str]]:
    """Returns (faculty_code, faculty_name, department_code) safely."""
    dept = course.department if course else None
    school = dept.school if dept else None
    if not school and room:
        school = room.faculty or (room.department.school if room.department else None)
        if not dept:
            dept = room.department
    fac_code = school.code if school else "TUKE"
    fac_name = school.name if school else "Technical University of Košice"
    dept_code = dept.code if dept else None
    return fac_code, fac_name, dept_code


def _build_semester_context(
    semester_id: int,
    allocation_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Preloads all semester TimetableSlots, ExamSchedules, and target allocation context
    in a small fixed number of queries for consistent, fast conflict evaluation.
    """
    all_slots = (
        TimetableSlot.query.join(CourseAllocation)
        .filter(CourseAllocation.semester_id == semester_id)
        .all()
    )
    all_exams = (
        ExamSchedule.query.join(CourseAllocation)
        .filter(CourseAllocation.semester_id == semester_id)
        .all()
    )

    rooms_by_id = {r.id: r for r in Room.query.all()}

    target_alloc = None
    target_lec_id = None
    target_student_ids: List[int] = []
    target_enrolled_count = 0
    peer_alloc_ids: set = set()

    if allocation_id:
        target_alloc = CourseAllocation.query.get(allocation_id)
        if target_alloc:
            target_lec_id = target_alloc.lecturer_id
            enrollments = Enrollment.query.filter_by(
                allocation_id=allocation_id,
                status="ENROLLED",
            ).all()
            target_student_ids = [e.student_id for e in enrollments]
            target_enrolled_count = len(target_student_ids) or 30

            if target_student_ids:
                peer_enrs = (
                    Enrollment.query.join(CourseAllocation)
                    .filter(
                        CourseAllocation.semester_id == semester_id,
                        Enrollment.student_id.in_(target_student_ids),
                        Enrollment.status == "ENROLLED",
                        Enrollment.allocation_id != allocation_id,
                    )
                    .all()
                )
                peer_alloc_ids = {e.allocation_id for e in peer_enrs}

    return {
        "semester_id": semester_id,
        "all_slots": all_slots,
        "all_exams": all_exams,
        "rooms_by_id": rooms_by_id,
        "target_alloc": target_alloc,
        "target_lec_id": target_lec_id,
        "target_student_ids": target_student_ids,
        "target_enrolled_count": target_enrolled_count,
        "peer_alloc_ids": peer_alloc_ids,
    }


def evaluate_slot_conflicts(
    db_session,
    semester_id: int,
    room_id: int,
    day_of_week: str,
    start_time: str,
    end_time: str,
    allocation_id: Optional[int] = None,
    specific_date: Optional[Any] = None,
    enforce_capacity: bool = True,
    ctx: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Single authoritative conflict-evaluation engine used by:
    - GET /api/academics/scheduler/occupancy
    - GET /api/academics/scheduler/free-options
    - POST /api/academics/scheduler/book

    Returns a dict:
      {
        "status": "FREE" | "OCCUPIED_CLASS" | "OCCUPIED_EXAM" | "CAPACITY_TOO_SMALL" | "LECTURER_CONFLICT" | "GROUP_CONFLICT",
        "conflict_type": None | "ROOM_CONFLICT" | "CAPACITY_INSUFFICIENT" | "LECTURER_CONFLICT" | "STUDENT_GROUP_CONFLICT",
        "reason": Optional[str],
        "occupant": Optional[dict],
      }
    """
    if ctx is None:
        ctx = _build_semester_context(semester_id=semester_id, allocation_id=allocation_id)

    spec_date = _parse_specific_date(specific_date)
    day_upper = (_date_to_day_code(spec_date) if (spec_date and (not day_of_week or day_of_week.upper() == "ALL")) else (day_of_week or "MON")).upper()
    st_norm = _normalize_time(start_time)
    et_norm = _normalize_time(end_time)

    room = ctx["rooms_by_id"].get(room_id) or Room.query.get(room_id)
    if not room:
        raise ValueError(f"Room {room_id} not found")

    room_label = room.room_number or room.room_code

    # ── 1. Room Occupancy (All Faculties: Exams first, then TimetableSlots) ──
    exam_match = None
    for e in ctx["all_exams"]:
        if not e.exam_date:
            continue
        if spec_date is not None:
            if e.exam_date != spec_date:
                continue
        else:
            if _date_to_day_code(e.exam_date) != day_upper:
                continue

        if _room_matches(room, e.room_id, e.room) and _overlaps(st_norm, et_norm, e.start_time, e.end_time):
            exam_match = e
            break

    if exam_match:
        alloc = exam_match.allocation
        course = alloc.course if alloc else None
        fac_code, fac_name, dept_code = _resolve_faculty_info(course, room)
        c_code = course.code if course else "EXAM"
        e_st = _normalize_time(exam_match.start_time)
        e_et = _normalize_time(exam_match.end_time)
        e_date_str = exam_match.exam_date.isoformat() if exam_match.exam_date else None
        return {
            "status": "OCCUPIED_EXAM",
            "conflict_type": "ROOM_CONFLICT",
            "reason": f"Room {room_label} has an exam ({c_code}, {fac_code}) on {e_date_str or day_upper} {e_st}–{e_et}.",
            "occupant": {
                "exam_id": exam_match.id,
                "course_code": c_code,
                "course_title": course.title if course else "End Semester Examination",
                "lecturer_name": alloc.lecturer.full_name if (alloc and alloc.lecturer) else "Faculty",
                "degree_code": course.program.code if (course and course.program) else None,
                "faculty_code": fac_code,
                "faculty_name": fac_name,
                "department_code": dept_code,
                "slot_type": "EXAM",
                "date": e_date_str,
                "start_time": e_st,
                "end_time": e_et,
                "enrolled_count": course.capacity if course else 60,
            },
        }

    slot_match = None
    for s in ctx["all_slots"]:
        if (s.day_of_week or "").upper() != day_upper:
            continue
        if _room_matches(room, s.room_id, s.room) and _overlaps(st_norm, et_norm, s.start_time, s.end_time):
            slot_match = s
            break

    if slot_match:
        alloc = slot_match.allocation
        course = alloc.course if alloc else None
        fac_code, fac_name, dept_code = _resolve_faculty_info(course, room)
        c_code = course.code if course else "UNKNOWN"
        s_st = _normalize_time(slot_match.start_time)
        s_et = _normalize_time(slot_match.end_time)
        return {
            "status": "OCCUPIED_CLASS",
            "conflict_type": "ROOM_CONFLICT",
            "reason": f"Room {room_label} is already occupied on {day_upper} {s_st}–{s_et} by {c_code} ({fac_code}).",
            "occupant": {
                "slot_id": slot_match.id,
                "course_code": c_code,
                "course_title": course.title if course else "Course Session",
                "lecturer_name": alloc.lecturer.full_name if (alloc and alloc.lecturer) else "Faculty",
                "degree_code": course.program.code if (course and course.program) else None,
                "faculty_code": fac_code,
                "faculty_name": fac_name,
                "department_code": dept_code,
                "slot_type": slot_match.slot_type or "LECTURE",
                "date": spec_date.isoformat() if spec_date else None,
                "start_time": s_st,
                "end_time": s_et,
                "enrolled_count": len(alloc.enrollments) if alloc else 30,
            },
        }

    # If no target allocation supplied, room is free
    target_alloc = ctx.get("target_alloc")
    if not target_alloc:
        return {
            "status": "FREE",
            "conflict_type": None,
            "reason": None,
            "occupant": None,
        }

    # ── 2. Room Capacity Check ───────────────────────────────────────────────
    enrolled_count = ctx.get("target_enrolled_count", 30)
    if enforce_capacity and room.capacity < enrolled_count:
        return {
            "status": "CAPACITY_TOO_SMALL",
            "conflict_type": "CAPACITY_INSUFFICIENT",
            "reason": f"Room {room_label} capacity ({room.capacity}) is insufficient for {enrolled_count} enrolled students.",
            "occupant": None,
        }

    # ── 3. Lecturer Conflict (All Faculties in same semester) ────────────────
    target_lec_id = ctx.get("target_lec_id")
    if target_lec_id is not None:
        for s in ctx["all_slots"]:
            if not s.allocation or s.allocation.lecturer_id != target_lec_id:
                continue
            if (s.day_of_week or "").upper() != day_upper:
                continue
            if _overlaps(st_norm, et_norm, s.start_time, s.end_time):
                c_code = s.allocation.course.code if s.allocation.course else "Course"
                s_st = _normalize_time(s.start_time)
                s_et = _normalize_time(s.end_time)
                return {
                    "status": "LECTURER_CONFLICT",
                    "conflict_type": "LECTURER_CONFLICT",
                    "reason": f"Lecturer is already scheduled for {c_code} on {day_upper} {s_st}–{s_et} (in {s.room}).",
                    "occupant": None,
                }

        for e in ctx["all_exams"]:
            if not e.allocation or e.allocation.lecturer_id != target_lec_id or not e.exam_date:
                continue
            if spec_date is not None:
                if e.exam_date != spec_date:
                    continue
            else:
                if _date_to_day_code(e.exam_date) != day_upper:
                    continue
            if _overlaps(st_norm, et_norm, e.start_time, e.end_time):
                c_code = e.allocation.course.code if e.allocation.course else "Exam"
                e_st = _normalize_time(e.start_time)
                e_et = _normalize_time(e.end_time)
                return {
                    "status": "LECTURER_CONFLICT",
                    "conflict_type": "LECTURER_CONFLICT",
                    "reason": f"Lecturer is supervising an exam for {c_code} on {e.exam_date.isoformat()} {e_st}–{e_et}.",
                    "occupant": None,
                }

    # ── 4. Student Cohort Conflict (Same semester, ENROLLED only) ────────────
    peer_alloc_ids = ctx.get("peer_alloc_ids") or set()
    if peer_alloc_ids:
        for s in ctx["all_slots"]:
            if s.allocation_id not in peer_alloc_ids:
                continue
            if (s.day_of_week or "").upper() != day_upper:
                continue
            if _overlaps(st_norm, et_norm, s.start_time, s.end_time):
                c_code = s.allocation.course.code if (s.allocation and s.allocation.course) else "Course"
                s_st = _normalize_time(s.start_time)
                s_et = _normalize_time(s.end_time)
                return {
                    "status": "GROUP_CONFLICT",
                    "conflict_type": "STUDENT_GROUP_CONFLICT",
                    "reason": f"Enrolled student cohort has a conflicting class ({c_code}) on {day_upper} {s_st}–{s_et}.",
                    "occupant": None,
                }

        for e in ctx["all_exams"]:
            if e.allocation_id not in peer_alloc_ids or not e.exam_date:
                continue
            if spec_date is not None:
                if e.exam_date != spec_date:
                    continue
            else:
                if _date_to_day_code(e.exam_date) != day_upper:
                    continue
            if _overlaps(st_norm, et_norm, e.start_time, e.end_time):
                c_code = e.allocation.course.code if (e.allocation and e.allocation.course) else "Exam"
                return {
                    "status": "GROUP_CONFLICT",
                    "conflict_type": "STUDENT_GROUP_CONFLICT",
                    "reason": f"Enrolled student cohort has an exam ({c_code}) on {e.exam_date.isoformat()} {_normalize_time(e.start_time)}–{_normalize_time(e.end_time)}.",
                    "occupant": None,
                }

    return {
        "status": "FREE",
        "conflict_type": None,
        "reason": None,
        "occupant": None,
    }


class SchedulerService:

    evaluate_slot_conflicts = staticmethod(evaluate_slot_conflicts)

    @staticmethod
    def get_occupancy_matrix(
        semester_id: Optional[int] = None,
        day_of_week: str = "ALL",
        allocation_id: Optional[int] = None,
        building: Optional[str] = None,
        room_type: Optional[str] = None,
        facility: Optional[str] = None,
        faculty: Optional[str] = None,
        min_capacity: Optional[int] = None,
        specific_date: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Builds the complete Visual Occupancy Matrix across ALL-faculty rooms x time blocks.
        Cell status: FREE | OCCUPIED_CLASS | OCCUPIED_EXAM | LECTURER_CONFLICT | GROUP_CONFLICT | CAPACITY_TOO_SMALL
        """
        if not semester_id:
            active_sem = Semester.query.filter_by(is_active=True).first()
            semester_id = active_sem.id if active_sem else 1

        spec_date = _parse_specific_date(specific_date)
        if spec_date and (not day_of_week or day_of_week.upper() != "ALL"):
            # If a specific date is picked, keep day_of_week aligned unless ALL
            if not day_of_week:
                day_of_week = _date_to_day_code(spec_date)

        # Filter matching rooms (never scoped to actor's department unless explicitly filtered)
        q = Room.query.filter_by(is_active=True)
        if building:
            q = q.filter(Room.building.ilike(f"%{building}%"))
        if room_type:
            q = q.filter(Room.room_type == room_type.upper())
        if min_capacity is not None:
            q = q.filter(Room.capacity >= int(min_capacity))

        rooms = q.order_by(Room.building.asc(), Room.room_number.asc()).all()

        if faculty and faculty.upper() != "ALL":
            fac_upper = faculty.strip().upper()
            filtered = []
            for r in rooms:
                r_fac = (r.faculty.code if r.faculty else (r.department.school.code if (r.department and r.department.school) else "")).upper()
                if r_fac == fac_upper:
                    filtered.append(r)
            rooms = filtered

        if facility:
            fac_lower = facility.lower()
            filtered_rooms = []
            for r in rooms:
                facs = [str(f).lower() for f in (r.facilities or [])]
                if any(fac_lower in f for f in facs):
                    filtered_rooms.append(r)
            rooms = filtered_rooms

        ctx = _build_semester_context(semester_id=semester_id, allocation_id=allocation_id)
        target_alloc = ctx.get("target_alloc")

        if spec_date and (not day_of_week):
            days_to_process = [_date_to_day_code(spec_date)]
        elif not day_of_week or day_of_week.upper() == "ALL":
            days_to_process = list(DAYS_OF_WEEK)
        else:
            days_to_process = [day_of_week.upper()]

        matrix = {}
        for d in days_to_process:
            day_matrix = []
            # Only pass specific_date if the day matches spec_date's weekday
            day_spec_date = spec_date if (spec_date and _date_to_day_code(spec_date) == d) else None

            for room in rooms:
                row = {
                    "room": room.to_dict(),
                    "slots": [],
                }
                for s_time, e_time in STANDARDIZED_TIME_BLOCKS:
                    block_label = f"{s_time}-{e_time}"
                    eval_res = evaluate_slot_conflicts(
                        db_session=db.session,
                        semester_id=semester_id,
                        room_id=room.id,
                        day_of_week=d,
                        start_time=s_time,
                        end_time=e_time,
                        allocation_id=allocation_id,
                        specific_date=day_spec_date,
                        enforce_capacity=True,
                        ctx=ctx,
                    )
                    row["slots"].append({
                        "time_block": block_label,
                        "start_time": s_time,
                        "end_time": e_time,
                        "status": eval_res["status"],
                        "conflict_type": eval_res["conflict_type"],
                        "reason": eval_res["reason"],
                        "occupant": eval_res["occupant"],
                    })
                day_matrix.append(row)
            matrix[d] = day_matrix

        all_schools = School.query.filter_by(is_archived=False).order_by(School.code.asc()).all()

        return {
            "semester_id": semester_id,
            "specific_date": spec_date.isoformat() if spec_date else None,
            "days": days_to_process,
            "time_blocks": [f"{s}-{e}" for s, e in STANDARDIZED_TIME_BLOCKS],
            "total_rooms": len(rooms),
            "faculties": [{"id": sc.id, "code": sc.code, "name": sc.name} for sc in all_schools],
            "allocation": target_alloc.to_dict() if target_alloc else None,
            "matrix": matrix,
        }

    @staticmethod
    def get_free_options(
        allocation_id: int,
        semester_id: Optional[int] = None,
        day_of_week: Optional[str] = None,
        slot_type: str = "LECTURE",
        room_type: Optional[str] = None,
        facility: Optional[str] = None,
        faculty: Optional[str] = None,
        specific_date: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Calculates all conflict-free timings for lecturer & student cohort,
        and provides ranked recommended (time, room) pairs using evaluate_slot_conflicts.
        """
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError(f"Allocation {allocation_id} not found")

        sem_id = semester_id or alloc.semester_id
        spec_date = _parse_specific_date(specific_date)
        ctx = _build_semester_context(semester_id=sem_id, allocation_id=allocation_id)
        enrolled_count = ctx["target_enrolled_count"] or 30

        rooms_q = Room.query.filter_by(is_active=True).filter(Room.capacity >= enrolled_count)
        if room_type:
            rooms_q = rooms_q.filter(Room.room_type == room_type.upper())
        available_rooms = rooms_q.order_by(Room.capacity.asc()).all()

        if faculty and faculty.upper() != "ALL":
            fac_upper = faculty.strip().upper()
            available_rooms = [
                r for r in available_rooms
                if (r.faculty.code if r.faculty else (r.department.school.code if (r.department and r.department.school) else "")).upper() == fac_upper
            ]

        if facility:
            fac_l = facility.lower()
            available_rooms = [
                r for r in available_rooms
                if any(fac_l in str(f).lower() for f in (r.facilities or []))
            ]

        days = [day_of_week.upper()] if (day_of_week and day_of_week.upper() != "ALL") else list(DAYS_OF_WEEK)

        free_timings = []
        recommended_pairs = []
        st_upper = (slot_type or "LECTURE").upper()

        for d in days:
            day_spec_date = spec_date if (spec_date and _date_to_day_code(spec_date) == d) else None
            for s_time, e_time in STANDARDIZED_TIME_BLOCKS:
                day_free_rooms = []
                for r in available_rooms:
                    ev = evaluate_slot_conflicts(
                        db_session=db.session,
                        semester_id=sem_id,
                        room_id=r.id,
                        day_of_week=d,
                        start_time=s_time,
                        end_time=e_time,
                        allocation_id=allocation_id,
                        specific_date=day_spec_date,
                        enforce_capacity=True,
                        ctx=ctx,
                    )
                    if ev["status"] == "FREE":
                        day_free_rooms.append(r)

                if day_free_rooms:
                    free_timings.append({
                        "day_of_week": d,
                        "start_time": s_time,
                        "end_time": e_time,
                        "time_block": f"{s_time}-{e_time}",
                        "label": f"{d} {s_time}–{e_time}",
                    })

                    for r in day_free_rooms:
                        score = 100
                        if st_upper in ("LAB", "PRACTICAL"):
                            if r.room_type in ("COMPUTER_LAB", "HARDWARE_LAB"):
                                score += 50
                        elif st_upper == "LECTURE":
                            if r.room_type in ("AUDITORIUM", "LECTURE_HALL"):
                                score += 50
                            elif r.room_type == "SEMINAR_ROOM":
                                score += 20
                        elif st_upper == "SEMINAR":
                            if r.room_type in ("SEMINAR_ROOM", "SMART_CLASSROOM", "STUDY_STUDIO"):
                                score += 50

                        wasted_seats = max(0, r.capacity - enrolled_count)
                        score -= min(30, wasted_seats // 2)

                        recommended_pairs.append({
                            "score": score,
                            "day_of_week": d,
                            "start_time": s_time,
                            "end_time": e_time,
                            "time_block": f"{s_time}-{e_time}",
                            "room": r.to_dict(),
                            "enrolled_count": enrolled_count,
                            "wasted_seats": wasted_seats,
                        })

        recommended_pairs.sort(key=lambda x: -x["score"])

        return {
            "allocation_id": allocation_id,
            "course": alloc.course.to_dict() if alloc.course else None,
            "enrolled_count": enrolled_count,
            "free_timings_count": len(free_timings),
            "free_timings": free_timings,
            "recommended_pairs": recommended_pairs[:30],
        }

    @staticmethod
    def book_slot(
        allocation_id: int,
        room_id: int,
        day_of_week: str,
        start_time: str,
        end_time: str,
        slot_type: str = "LECTURE",
        actor_user_id: Optional[int] = None,
        actor_role: Optional[str] = None,
        enforce_capacity: bool = True,
        specific_date: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Executes safe booking using the exact same evaluate_slot_conflicts engine as the matrix.
        On conflict, raises SchedulerConflictException containing exact reason and free alternatives.
        """
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError(f"CourseAllocation {allocation_id} not found")

        room = Room.query.get(room_id)
        if not room:
            raise ValueError(f"Room {room_id} not found")

        spec_date = _parse_specific_date(specific_date)
        day_upper = (_date_to_day_code(spec_date) if (spec_date and (not day_of_week or day_of_week.upper() == "ALL")) else (day_of_week or "MON")).upper()
        st_norm = _normalize_time(start_time)
        et_norm = _normalize_time(end_time)

        if _to_minutes(et_norm) <= _to_minutes(st_norm):
            raise ValueError("end_time must be after start_time")

        eval_res = evaluate_slot_conflicts(
            db_session=db.session,
            semester_id=alloc.semester_id,
            room_id=room.id,
            day_of_week=day_upper,
            start_time=st_norm,
            end_time=et_norm,
            allocation_id=allocation_id,
            specific_date=spec_date,
            enforce_capacity=enforce_capacity,
        )

        if eval_res["status"] != "FREE":
            suggested_rooms = []
            suggested_timings = []
            try:
                opts = SchedulerService.get_free_options(
                    allocation_id=allocation_id,
                    semester_id=alloc.semester_id,
                    day_of_week=day_upper,
                    slot_type=slot_type,
                    specific_date=spec_date,
                )
                seen_room_ids = set()
                for p in opts["recommended_pairs"]:
                    rm = p["room"]
                    if rm["id"] != room.id and rm["id"] not in seen_room_ids:
                        seen_room_ids.add(rm["id"])
                        suggested_rooms.append(rm)
                        if len(suggested_rooms) >= 6:
                            break
                suggested_timings = opts["free_timings"][:6]
            except Exception as e:
                logger.error("[scheduler] Error generating conflict suggestions: %s", e)

            raise SchedulerConflictException(
                conflict_type=eval_res["conflict_type"] or "ROOM_CONFLICT",
                message=eval_res["reason"] or "Requested slot conflicts with an existing schedule.",
                suggested_free_rooms=suggested_rooms,
                suggested_free_timings=suggested_timings,
            )

        slot = TimetableSlot(
            allocation_id=allocation_id,
            room=room.room_code,
            room_id=room.id,
            session_date=spec_date,
            day_of_week=day_upper,
            start_time=st_norm,
            end_time=et_norm,
            slot_type=(slot_type or "LECTURE").upper(),
        )
        db.session.add(slot)
        db.session.flush()

        record_audit(
            action_type="CLASS_SCHEDULED",
            target_entity="TIMETABLE_SLOT",
            target_entity_id=str(slot.id),
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            after_state=slot.to_dict(),
            reason=f"Scheduled class for {alloc.course.code if alloc.course else 'Course'} in room {room.room_number}",
        )
        db.session.commit()

        return slot.to_dict()

    @staticmethod
    def delete_slot(slot_id: int, actor_user_id: Optional[int] = None, actor_role: Optional[str] = None):
        """Removes a timetable slot with audit logging."""
        slot = TimetableSlot.query.get(slot_id)
        if not slot:
            raise ValueError(f"Timetable slot {slot_id} not found")

        prev_state = slot.to_dict()
        record_audit(
            action_type="CLASS_UNSCHEDULED",
            target_entity="TIMETABLE_SLOT",
            target_entity_id=str(slot.id),
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            before_state=prev_state,
            reason=f"Removed timetable slot for allocation {slot.allocation_id}",
        )
        db.session.delete(slot)
        db.session.commit()


class SchedulerConflictException(Exception):
    def __init__(self, conflict_type: str, message: str, suggested_free_rooms=None, suggested_free_timings=None):
        super().__init__(message)
        self.conflict_type = conflict_type
        self.message = message
        self.suggested_free_rooms = suggested_free_rooms or []
        self.suggested_free_timings = suggested_free_timings or []
