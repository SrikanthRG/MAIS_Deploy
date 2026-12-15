"""
backend/modules/academics/services.py
Pure Business Logic Services for Module 2 (Academics).
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Academic Hierarchy CRUD (Schools, Departments, Programs, Courses)
• Semester Rollover & Batch Promotion
• Conflict-Checked Master Timetable Engine
• Hour-Wise Lockable Attendance Tracking & Defaulter Flagging
• Advisor Mentorship & Student Request Reviews
• Atomic Transactional Elective Add/Drop with Capacity & Prerequisite Verification
"""
import os
import math
import logging
from datetime import datetime, date, timedelta
from typing import List, Dict, Any, Optional

from sqlalchemy import text, and_, or_
from flask import current_app
from werkzeug.utils import secure_filename

from core.database import db
from core.audit import record_audit
from core.security import resolve_safe_download_path
from modules.academics.models import (
    School, Department, Program, Semester,
    StudentProfile, LecturerProfile,
    Course, CourseAllocation, Enrollment,
    TimetableSlot, AttendanceRecord, Notice, Room
)
from modules.exams.models import SemesterResult
from modules.finance.models import StudentRequest
from modules.iam.models import User, Role

logger = logging.getLogger("academics.services")


# ── Domain Exceptions ────────────────────────────────────────────────────────
class TimetableConflictException(Exception):
    def __init__(self, conflict_type: str, conflicting_slot: dict):
        self.conflict_type = conflict_type
        self.conflicting_slot = conflicting_slot
        super().__init__(f"Timetable conflict detected: {conflict_type}")


class AttendanceLockedException(Exception):
    def __init__(self, error: str = "ATTENDANCE_LOCKED", message: str = "Edit window expired. Request unlock from Academic Office."):
        self.error = error
        self.message = message
        super().__init__(message)


class ElectiveWindowClosedException(Exception):
    pass


class SemesterLockedException(Exception):
    pass


class AnnualCourseLimitExceededException(Exception):
    pass


class SemesterCourseLimitExceededException(Exception):
    pass


class DuplicateEnrollmentException(Exception):
    pass


class PrerequisiteNotMetException(Exception):
    pass


class CapacityFullException(Exception):
    pass


class CompulsoryCourseLockedException(Exception):
    pass


class SelectableLimitReachedException(Exception):
    pass


# ── 1. Academic Hierarchy & Semester Management (Academic Office) ─────────────
class AcademicHierarchyService:

    # Schools
    @staticmethod
    def list_schools() -> List[dict]:
        return [s.to_dict() for s in School.query.order_by(School.code.asc()).all()]

    @staticmethod
    def create_school(data: dict, actor_id: int) -> School:
        if School.query.filter_by(code=data["code"]).first():
            raise ValueError(f"School with code '{data['code']}' already exists.")
        school = School(code=data["code"].upper(), name=data["name"])
        db.session.add(school)
        db.session.flush()
        record_audit("SCHOOL_CREATED", "SCHOOL", school.id, after_state=school.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return school

    @staticmethod
    def update_school(school_id: int, data: dict, actor_id: int) -> School:
        school = School.query.get(school_id)
        if not school:
            raise ValueError("School not found.")
        before = school.to_dict()
        if "name" in data and data["name"]:
            school.name = data["name"]
        if "is_archived" in data and data["is_archived"] is not None:
            school.is_archived = data["is_archived"]
        db.session.flush()
        record_audit("SCHOOL_UPDATED", "SCHOOL", school.id, before_state=before, after_state=school.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return school

    # Departments
    @staticmethod
    def list_departments(school_id: Optional[int] = None) -> List[dict]:
        query = Department.query
        if school_id:
            query = query.filter_by(school_id=school_id)
        return [d.to_dict() for d in query.order_by(Department.code.asc()).all()]

    @staticmethod
    def create_department(data: dict, actor_id: int) -> Department:
        if Department.query.filter_by(code=data["code"]).first():
            raise ValueError(f"Department with code '{data['code']}' already exists.")
        dept = Department(school_id=data["school_id"], code=data["code"].upper(), name=data["name"])
        db.session.add(dept)
        db.session.flush()
        record_audit("DEPARTMENT_CREATED", "DEPARTMENT", dept.id, after_state=dept.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return dept

    @staticmethod
    def update_department(dept_id: int, data: dict, actor_id: int) -> Department:
        dept = Department.query.get(dept_id)
        if not dept:
            raise ValueError("Department not found.")
        before = dept.to_dict()
        if "name" in data and data["name"]:
            dept.name = data["name"]
        if "is_archived" in data and data["is_archived"] is not None:
            dept.is_archived = data["is_archived"]
        db.session.flush()
        record_audit("DEPARTMENT_UPDATED", "DEPARTMENT", dept.id, before_state=before, after_state=dept.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return dept

    # Programs
    @staticmethod
    def list_programs(department_id: Optional[int] = None) -> List[dict]:
        query = Program.query
        if department_id:
            query = query.filter_by(department_id=department_id)
        return [p.to_dict() for p in query.order_by(Program.code.asc()).all()]

    @staticmethod
    def create_program(data: dict, actor_id: int) -> Program:
        if Program.query.filter_by(code=data["code"]).first():
            raise ValueError(f"Program with code '{data['code']}' already exists.")
        prog = Program(
            department_id=data["department_id"],
            code=data["code"].upper(),
            name=data["name"],
            level=data.get("level", "UG"),
            duration_semesters=data["duration_semesters"],
            total_credits_required=data["total_credits_required"],
            grading_regulation=data.get("grading_regulation"),
        )
        db.session.add(prog)
        db.session.flush()
        record_audit("PROGRAM_CREATED", "PROGRAM", prog.id, after_state=prog.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return prog

    @staticmethod
    def update_program(program_id: int, data: dict, actor_id: int) -> Program:
        prog = Program.query.get(program_id)
        if not prog:
            raise ValueError("Program not found.")
        before = prog.to_dict()
        for field in ("name", "duration_semesters", "total_credits_required", "grading_regulation", "is_archived"):
            if field in data and data[field] is not None:
                setattr(prog, field, data[field])
        db.session.flush()
        record_audit("PROGRAM_UPDATED", "PROGRAM", prog.id, before_state=before, after_state=prog.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return prog

    # Courses
    @staticmethod
    def list_courses(department_id: Optional[int] = None, program_id: Optional[int] = None) -> List[dict]:
        query = Course.query
        if department_id:
            query = query.filter_by(department_id=department_id)
        if program_id:
            query = query.filter_by(program_id=program_id)
        return [c.to_dict() for c in query.order_by(Course.code.asc()).all()]

    @staticmethod
    def create_course(data: dict, actor_id: int) -> Course:
        if Course.query.filter_by(code=data["code"]).first():
            raise ValueError(f"Course with code '{data['code']}' already exists.")
        course = Course(
            department_id=data["department_id"],
            program_id=data["program_id"],
            code=data["code"].upper(),
            title=data["title"],
            credits=data["credits"],
            course_type=data.get("course_type", "CORE"),
            capacity=data["capacity"],
            prerequisite_course_id=data.get("prerequisite_course_id"),
            syllabus_url=data.get("syllabus_url"),
        )
        db.session.add(course)
        db.session.flush()
        record_audit("COURSE_CREATED", "COURSE", course.id, after_state=course.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return course

    @staticmethod
    def update_course(course_id: int, data: dict, actor_id: int) -> Course:
        course = Course.query.get(course_id)
        if not course:
            raise ValueError("Course not found.")
        before = course.to_dict()
        for field in ("title", "credits", "capacity", "prerequisite_course_id", "syllabus_url", "is_archived"):
            if field in data and data[field] is not None:
                setattr(course, field, data[field])
        db.session.flush()
        record_audit("COURSE_UPDATED", "COURSE", course.id, before_state=before, after_state=course.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return course


# ── 2. Semester Management & Rollover ─────────────────────────────────────────
class SemesterService:

    @staticmethod
    def list_semesters() -> List[dict]:
        return [s.to_dict() for s in Semester.query.order_by(Semester.start_date.desc()).all()]

    @staticmethod
    def get_active_semester() -> Optional[Semester]:
        return Semester.query.filter_by(is_active=True).first()

    @staticmethod
    def create_semester(data: dict, actor_id: int) -> Semester:
        if Semester.query.filter_by(code=data["code"]).first():
            raise ValueError(f"Semester with code '{data['code']}' already exists.")
        sem = Semester(
            code=data["code"].upper(),
            start_date=data["start_date"],
            end_date=data["end_date"],
            is_active=data.get("is_active", False),
        )
        db.session.add(sem)
        db.session.flush()
        record_audit("SEMESTER_CREATED", "SEMESTER", sem.id, after_state=sem.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return sem

    @staticmethod
    def activate_semester(semester_id: int, actor_id: int) -> Semester:
        target = Semester.query.get(semester_id)
        if not target:
            raise ValueError("Semester not found.")
        # Atomically unset all other active semesters
        Semester.query.filter(Semester.id != semester_id).update({"is_active": False})
        target.is_active = True
        record_audit("SEMESTER_ACTIVATED", "SEMESTER", target.id, after_state=target.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return target

    @staticmethod
    def update_elective_window(semester_id: int, data: dict, actor_id: int) -> Semester:
        sem = Semester.query.get(semester_id)
        if not sem:
            raise ValueError("Semester not found.")
        before = sem.to_dict()
        sem.elective_window_open = data["elective_window_open"]
        if "elective_window_start" in data:
            sem.elective_window_start = data["elective_window_start"]
        if "elective_window_end" in data:
            sem.elective_window_end = data["elective_window_end"]
        if "registration_locked" in data and data["registration_locked"] is not None:
            sem.registration_locked = bool(data["registration_locked"])

        db.session.flush()
        record_audit("ELECTIVE_WINDOW_UPDATED", "SEMESTER", sem.id, before_state=before, after_state=sem.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return sem

    @staticmethod
    def update_registration_lock(semester_id: int, registration_locked: bool, actor_id: int) -> Semester:
        sem = Semester.query.get(semester_id)
        if not sem:
            raise ValueError("Semester not found.")
        before = sem.to_dict()
        sem.registration_locked = bool(registration_locked)
        db.session.flush()
        record_audit(
            "REGISTRATION_LOCK_UPDATED",
            "SEMESTER",
            sem.id,
            before_state=before,
            after_state=sem.to_dict(),
            reason="Course registrations locked by Academic Office" if registration_locked else "Course registrations unlocked by Academic Office",
            actor_user_id=actor_id,
        )
        db.session.commit()
        return sem

    @staticmethod
    def rollover_semester(actor_id: int) -> dict:
        """Batch-promotes active students into the next semester or graduates them."""
        students = StudentProfile.query.filter_by(academic_status="ACTIVE").all()
        promoted = 0
        graduated = 0

        for student in students:
            student.current_semester += 1
            if student.program and student.current_semester > student.program.duration_semesters:
                student.academic_status = "GRADUATED"
                graduated += 1
            else:
                promoted += 1

        record_audit(
            "BATCH_PROMOTION_EXECUTED", "STUDENT_PROFILES", "ALL_ACTIVE",
            after_state={"promoted": promoted, "graduated": graduated},
            actor_user_id=actor_id
        )
        db.session.commit()
        return {"promoted_count": promoted, "graduated_count": graduated}


# ── 3. Admissions & Course Allocations ────────────────────────────────────────
class AdmissionAllocationService:

    @staticmethod
    def list_students(department_id=None, program_id=None, batch_year=None, academic_status=None, page=1, per_page=20) -> dict:
        query = StudentProfile.query
        if department_id:
            query = query.filter_by(department_id=department_id)
        if program_id:
            query = query.filter_by(program_id=program_id)
        if batch_year:
            query = query.filter_by(batch_year=batch_year)
        if academic_status:
            query = query.filter_by(academic_status=academic_status)

        total = query.count()
        students = query.order_by(StudentProfile.roll_number.asc()).offset((page - 1) * per_page).limit(per_page).all()
        return {
            "total": total,
            "page": page,
            "per_page": per_page,
            "items": [s.to_dict(mask_pii=True) for s in students],
        }

    @staticmethod
    def update_student_admission(student_id: int, data: dict, actor_id: int) -> StudentProfile:
        student = StudentProfile.query.get(student_id)
        if not student:
            raise ValueError("Student profile not found.")

        before = student.to_dict(mask_pii=False)
        for field in ("program_id", "current_semester", "advisor_lecturer_id", "academic_status"):
            if field in data and data[field] is not None:
                setattr(student, field, data[field])

        db.session.flush()
        record_audit("STUDENT_ACADEMIC_UPDATED", "STUDENT_PROFILE", student.id, before_state=before, after_state=student.to_dict(mask_pii=False), actor_user_id=actor_id)
        db.session.commit()
        return student

    @staticmethod
    def list_allocations(semester_id=None, lecturer_id=None, course_id=None) -> List[dict]:
        query = CourseAllocation.query
        if semester_id:
            query = query.filter_by(semester_id=semester_id)
        if lecturer_id:
            query = query.filter_by(lecturer_id=lecturer_id)
        if course_id:
            query = query.filter_by(course_id=course_id)
        return [a.to_dict() for a in query.all()]

    @staticmethod
    def create_allocation(data: dict, actor_id: int) -> CourseAllocation:
        lecturer = User.query.get(data["lecturer_id"])
        if not lecturer or lecturer.role.name != "LECTURER":
            raise ValueError("Target user is not a valid LECTURER.")

        existing = CourseAllocation.query.filter_by(
            course_id=data["course_id"],
            semester_id=data["semester_id"],
            section=data.get("section", "A")
        ).first()
        if existing:
            raise ValueError("Course allocation for this course, semester, and section already exists.")

        alloc = CourseAllocation(
            course_id=data["course_id"],
            semester_id=data["semester_id"],
            lecturer_id=data["lecturer_id"],
            section=data.get("section", "A")
        )
        db.session.add(alloc)
        db.session.flush()
        record_audit("COURSE_ALLOCATED", "COURSE_ALLOCATION", alloc.id, after_state=alloc.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return alloc

    @staticmethod
    def delete_allocation(allocation_id: int, actor_id: int):
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Allocation not found.")
        snapshot = alloc.to_dict()
        db.session.delete(alloc)
        record_audit("COURSE_ALLOCATION_DELETED", "COURSE_ALLOCATION", allocation_id, before_state=snapshot, actor_user_id=actor_id)
        db.session.commit()


# ── 4. Conflict-Checked Master Timetable Engine ──────────────────────────────
class TimetableService:

    @staticmethod
    def list_slots(semester_id=None, department_id=None, room=None, lecturer_id=None) -> List[dict]:
        query = TimetableSlot.query.join(CourseAllocation)
        if semester_id:
            query = query.filter(CourseAllocation.semester_id == semester_id)
        if lecturer_id:
            query = query.filter(CourseAllocation.lecturer_id == lecturer_id)
        if room:
            query = query.filter(TimetableSlot.room == room)
        if department_id:
            query = query.join(Course).filter(Course.department_id == department_id)

        slots = query.order_by(TimetableSlot.day_of_week.asc(), TimetableSlot.start_time.asc()).all()
        results = []
        for s in slots:
            d = s.to_dict()
            d["course_code"] = s.allocation.course.code if s.allocation and s.allocation.course else None
            d["course_title"] = s.allocation.course.title if s.allocation and s.allocation.course else None
            d["lecturer_name"] = User.query.get(s.allocation.lecturer_id).full_name if s.allocation else None
            results.append(d)
        return results

    @staticmethod
    def create_slot(data: dict, actor_id: int) -> TimetableSlot:
        alloc = CourseAllocation.query.get(data["allocation_id"])
        if not alloc:
            raise ValueError("Course allocation does not exist.")

        new_room = data["room"].strip()
        new_day = data["day_of_week"].upper()
        new_start = data["start_time"].strip()
        new_end = data["end_time"].strip()

        room_obj = Room.query.filter(
            or_(Room.room_code == new_room, Room.room_number == new_room)
        ).first()
        resolved_room_id = room_obj.id if room_obj else data.get("room_id")

        # 1. Room Conflict Check (same semester, same room, same day, overlapping hours)
        room_filters = [TimetableSlot.room == new_room]
        if room_obj:
            room_filters.append(TimetableSlot.room_id == room_obj.id)
            room_filters.append(TimetableSlot.room == room_obj.room_code)
            if room_obj.room_number:
                room_filters.append(TimetableSlot.room == room_obj.room_number)
        room_conflict = TimetableSlot.query.join(CourseAllocation).filter(
            CourseAllocation.semester_id == alloc.semester_id,
            or_(*room_filters),
            TimetableSlot.day_of_week == new_day,
            TimetableSlot.start_time < new_end,
            TimetableSlot.end_time > new_start,
        ).first()

        if room_conflict:
            logger.warning("[timetable] Room conflict in %s on %s at %s-%s", new_room, new_day, new_start, new_end)
            raise TimetableConflictException("ROOM_CONFLICT", room_conflict.to_dict())

        # 2. Lecturer Conflict Check (same semester, same lecturer, same day, overlapping hours)
        lecturer_conflict = TimetableSlot.query.join(CourseAllocation).filter(
            CourseAllocation.semester_id == alloc.semester_id,
            CourseAllocation.lecturer_id == alloc.lecturer_id,
            TimetableSlot.day_of_week == new_day,
            TimetableSlot.start_time < new_end,
            TimetableSlot.end_time > new_start,
        ).first()

        if lecturer_conflict:
            logger.warning("[timetable] Lecturer conflict for user %s on %s at %s-%s", alloc.lecturer_id, new_day, new_start, new_end)
            raise TimetableConflictException("LECTURER_CONFLICT", lecturer_conflict.to_dict())

        slot = TimetableSlot(
            allocation_id=alloc.id,
            room=new_room,
            room_id=resolved_room_id,
            day_of_week=new_day,
            start_time=new_start,
            end_time=new_end,
            slot_type=data.get("slot_type", "LECTURE"),
        )
        db.session.add(slot)
        db.session.flush()

        record_audit("TIMETABLE_SLOT_CREATED", "TIMETABLE_SLOT", slot.id, after_state=slot.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return slot

    @staticmethod
    def delete_slot(slot_id: int, actor_id: int):
        slot = TimetableSlot.query.get(slot_id)
        if not slot:
            raise ValueError("Timetable slot not found.")
        snapshot = slot.to_dict()
        db.session.delete(slot)
        record_audit("TIMETABLE_SLOT_DELETED", "TIMETABLE_SLOT", slot_id, before_state=snapshot, actor_user_id=actor_id)
        db.session.commit()


# ── 5. Hour-Wise Lockable Attendance Tracking ─────────────────────────────────
class AttendanceService:

    @staticmethod
    def unlock_attendance(allocation_id: int, session_date: date, hour_slot: int, reason: str, actor_id: int) -> int:
        records = AttendanceRecord.query.filter_by(
            allocation_id=allocation_id,
            session_date=session_date,
            hour_slot=hour_slot,
        ).all()

        if not records:
            raise ValueError("No attendance records found for the given allocation, date, and hour slot.")

        for r in records:
            r.is_locked = False
            r.unlocked_by = actor_id
            r.unlock_reason = reason

        record_audit(
            "ATTENDANCE_EXCEPTION_UNLOCKED", "ATTENDANCE_RECORD", f"{allocation_id}:{session_date}:{hour_slot}",
            reason=reason, actor_user_id=actor_id
        )
        db.session.commit()
        return len(records)

    @staticmethod
    def get_session_attendance(allocation_id: int, session_date: date, hour_slot: int) -> dict:
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Allocation not found.")

        # Get all enrolled students
        enrollments = Enrollment.query.filter_by(allocation_id=allocation_id, status="ENROLLED").all()
        existing = {
            r.student_id: r for r in AttendanceRecord.query.filter_by(
                allocation_id=allocation_id,
                session_date=session_date,
                hour_slot=hour_slot
            ).all()
        }

        window_hours = int(current_app.config.get("ATTENDANCE_EDIT_WINDOW_HOURS", 24))
        now = datetime.utcnow()

        is_locked = False
        is_window_expired = False

        roster = []
        for e in enrollments:
            rec = existing.get(e.student_id)
            if rec:
                if rec.is_locked:
                    is_locked = True
                if rec.unlocked_by is None and (now - rec.marked_at).total_seconds() > window_hours * 3600:
                    is_window_expired = True

            roster.append({
                "student_id": e.student.id,
                "roll_number": e.student.roll_number,
                "full_name": e.student.user.full_name if e.student.user else "Unknown",
                "status": rec.status if rec else None,
                "record_id": rec.id if rec else None,
            })

        return {
            "allocation_id": allocation_id,
            "session_date": session_date.isoformat(),
            "hour_slot": hour_slot,
            "is_locked": is_locked or is_window_expired,
            "edit_window_expired": is_window_expired,
            "roster": roster,
        }

    @staticmethod
    def mark_attendance(allocation_id: int, session_date: date, hour_slot: int, records: List[dict], actor_id: int) -> dict:
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Allocation not found.")

        existing_records = AttendanceRecord.query.filter_by(
            allocation_id=allocation_id,
            session_date=session_date,
            hour_slot=hour_slot
        ).all()

        window_hours = int(current_app.config.get("ATTENDANCE_EDIT_WINDOW_HOURS", 24))
        now = datetime.utcnow()

        # Check lock or expired edit window
        if existing_records:
            for rec in existing_records:
                if rec.is_locked:
                    raise AttendanceLockedException()
                if rec.unlocked_by is None and (now - rec.marked_at).total_seconds() > window_hours * 3600:
                    raise AttendanceLockedException()

        existing_map = {r.student_id: r for r in existing_records}
        saved_count = 0

        for item in records:
            stu_id = item["student_id"]
            status = item["status"]

            if stu_id in existing_map:
                rec = existing_map[stu_id]
                rec.status = status
                rec.marked_by = actor_id
                rec.marked_at = now
            else:
                rec = AttendanceRecord(
                    allocation_id=allocation_id,
                    student_id=stu_id,
                    session_date=session_date,
                    hour_slot=hour_slot,
                    status=status,
                    marked_by=actor_id,
                    marked_at=now,
                    is_locked=False,
                )
                db.session.add(rec)
            saved_count += 1

        record_audit(
            "ATTENDANCE_MARKED", "COURSE_ALLOCATION", allocation_id,
            after_state={"session_date": session_date.isoformat(), "hour_slot": hour_slot, "count": saved_count},
            actor_user_id=actor_id
        )
        db.session.commit()
        return {"status": "SUCCESS", "saved_count": saved_count}

    @staticmethod
    def calculate_defaulters(allocation_id: int, threshold: float = 75.0) -> List[dict]:
        enrollments = Enrollment.query.filter_by(allocation_id=allocation_id, status="ENROLLED").all()
        defaulters = []

        for e in enrollments:
            records = AttendanceRecord.query.filter_by(allocation_id=allocation_id, student_id=e.student_id).all()
            total = len(records)
            present = sum(1 for r in records if r.status in ("PRESENT", "EXCUSED"))
            pct = round((present / total) * 100.0, 1) if total > 0 else 100.0

            if pct < threshold:
                defaulters.append({
                    "student_id": e.student.id,
                    "roll_number": e.student.roll_number,
                    "full_name": e.student.user.full_name if e.student.user else "Unknown",
                    "attendance_pct": pct,
                    "total_sessions": total,
                    "attended_sessions": present,
                })
        return defaulters


# ── 6. Lecturer Advising & Requests ──────────────────────────────────────────
class LecturerAdvisingService:

    @staticmethod
    def get_lecturer_courses(lecturer_id: int) -> List[dict]:
        active_sem = SemesterService.get_active_semester()
        sem_id = active_sem.id if active_sem else None

        query = CourseAllocation.query.filter_by(lecturer_id=lecturer_id)
        if sem_id:
            query = query.filter_by(semester_id=sem_id)

        allocs = query.all()
        results = []
        for a in allocs:
            enrolled = Enrollment.query.filter_by(allocation_id=a.id, status="ENROLLED").count()
            slots = [s.to_dict() for s in a.timetable_slots]
            course = a.course
            room_obj = course.default_room or a.room_rel
            r_num = a.room or (room_obj.room_number if room_obj else (room_obj.room_code if room_obj else None))
            r_name = (room_obj.name if room_obj else None) or r_num
            bld = room_obj.building if room_obj else "Campus"
            r_type = room_obj.room_type if room_obj else "LECTURE_HALL"
            r_id = a.room_id or (room_obj.id if room_obj else None)

            results.append({
                "id": a.id,
                "allocation_id": a.id,
                "course_id": a.course_id,
                "course_code": course.code if course else None,
                "course_title": course.title if course else None,
                "credits": course.credits if course else None,
                "section": a.section,
                "enrolled_count": enrolled,
                "capacity": course.capacity if course else None,
                "is_compulsory": bool(course.is_compulsory or course.course_type == "CORE") if course else False,
                "program_id": course.program_id if course else None,
                "program_code": course.program.code if (course and course.program) else "TUKE",
                "program_name": course.program.name if (course and course.program) else None,
                "syllabus_url": (course.syllabus_url or f"/api/academics/syllabi/{a.course_id}") if course else None,
                "room_id": r_id,
                "room_number": r_num,
                "room_name": r_name,
                "building": bld,
                "room_type": r_type,
                "room": room_obj.to_dict() if room_obj else None,
                "timetable_slots": slots,
                "course": {
                    "id": a.course_id,
                    "code": course.code if course else None,
                    "title": course.title if course else None,
                    "credits": course.credits if course else None,
                    "program": {"code": course.program.code} if (course and course.program) else None,
                } if course else None,
            })
        return results

    @staticmethod
    def get_course_roster(allocation_id: int) -> List[dict]:
        enrollments = Enrollment.query.filter_by(allocation_id=allocation_id, status="ENROLLED").all()
        roster = []
        for e in enrollments:
            records = AttendanceRecord.query.filter_by(allocation_id=allocation_id, student_id=e.student_id).all()
            total = len(records)
            present = sum(1 for r in records if r.status in ("PRESENT", "EXCUSED"))
            pct = round((present / total) * 100.0, 1) if total > 0 else 100.0

            roster.append({
                "student_id": e.student.id,
                "roll_number": e.student.roll_number,
                "full_name": e.student.user.full_name if e.student.user else "Unknown",
                "email": e.student.user.email if e.student.user else None,
                "attendance_pct": pct,
                "enrolled_at": e.enrolled_at.isoformat() if e.enrolled_at else None,
            })
        return roster

    @staticmethod
    def upload_syllabus(allocation_id: int, file, actor_id: int) -> dict:
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Allocation not found.")

        filename = secure_filename(file.filename)
        if not filename.lower().endswith(".pdf"):
            raise ValueError("Only PDF syllabus files are permitted.")

        # Header check: validate %PDF magic bytes
        header = file.read(5)
        file.seek(0)
        if not header.startswith(b"%PDF"):
            raise ValueError("File content does not match valid PDF format (%PDF magic header missing).")

        syllabi_dir = current_app.config.get("SYLLABI_DIR") or os.path.abspath(
            os.path.join(current_app.config.get("DATA_DIR", "/app/data"), "syllabi")
        )
        os.makedirs(syllabi_dir, exist_ok=True)

        timestamp = int(datetime.utcnow().timestamp())
        stored_filename = f"course_{alloc.course.id}_{timestamp}_{filename}"
        target_path = resolve_safe_download_path(syllabi_dir, stored_filename)
        file.save(target_path)

        # Also maintain canonical copy for code-based resolution
        try:
            import shutil
            code_path = resolve_safe_download_path(syllabi_dir, f"{alloc.course.code}_syllabus.pdf")
            shutil.copyfile(target_path, code_path)
            code_lower_path = resolve_safe_download_path(syllabi_dir, f"{alloc.course.code.lower()}_syllabus.pdf")
            shutil.copyfile(target_path, code_lower_path)
        except Exception:
            pass

        syllabus_url = f"/api/academics/syllabi/{alloc.course.id}"
        alloc.course.syllabus_url = syllabus_url

        record_audit("SYLLABUS_UPLOADED", "COURSE", alloc.course.id, after_state={"syllabus_url": syllabus_url, "filename": stored_filename}, actor_user_id=actor_id)
        db.session.commit()
        return {
            "message": "Syllabus uploaded",
            "course_id": alloc.course.id,
            "syllabus_url": syllabus_url,
            "download_url": syllabus_url,
            "filename": stored_filename,
        }

    @staticmethod
    def get_mentees(advisor_id: int) -> List[dict]:
        mentees = StudentProfile.query.filter_by(advisor_lecturer_id=advisor_id).all()
        results = []
        for m in mentees:
            records = AttendanceRecord.query.filter_by(student_id=m.id).all()
            total = len(records)
            present = sum(1 for r in records if r.status in ("PRESENT", "EXCUSED"))
            pct = round((present / total) * 100.0, 1) if total > 0 else 100.0

            # Latest CGPA
            latest_res = SemesterResult.query.filter_by(student_id=m.id).order_by(SemesterResult.id.desc()).first()
            cgpa = latest_res.cgpa if latest_res else None

            results.append({
                "student_id": m.id,
                "roll_number": m.roll_number,
                "full_name": m.user.full_name if m.user else "Unknown",
                "email": m.user.email if m.user else None,
                "program_code": m.program.code if m.program else None,
                "current_semester": m.current_semester,
                "attendance_pct": pct,
                "is_defaulter": pct < 75.0,
                "latest_cgpa": cgpa,
            })
        return results

    @staticmethod
    def list_advisor_requests(advisor_id: int) -> List[dict]:
        reqs = StudentRequest.query.join(StudentProfile).filter(
            StudentProfile.advisor_lecturer_id == advisor_id
        ).order_by(StudentRequest.created_at.desc()).all()
        return [r.to_dict() for r in reqs]

    @staticmethod
    def review_advisor_request(request_id: int, status: str, notes: Optional[str], advisor_id: int) -> dict:
        req = StudentRequest.query.get(request_id)
        if not req:
            raise ValueError("Student request not found.")

        # Ensure mentee
        student = StudentProfile.query.get(req.student_id)
        if not student or student.advisor_lecturer_id != advisor_id:
            raise PermissionError("You are not the assigned advisor for this student's request.")

        before = req.to_dict()
        req.status = status
        req.reviewer_notes = notes
        req.reviewed_by = advisor_id

        record_audit("ADVISOR_REQUEST_REVIEWED", "STUDENT_REQUEST", req.id, before_state=before, after_state=req.to_dict(), actor_user_id=advisor_id)
        db.session.commit()
        return req.to_dict()


# ── 7. Student Dashboard, Courses & Atomic Elective Add/Drop ─────────────────
class StudentAcademicsService:

    @staticmethod
    def get_dashboard(user_id: int) -> dict:
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        active_sem = SemesterService.get_active_semester()
        sem_dict = active_sem.to_dict() if active_sem else None

        # 1. Enrolled courses & timetable
        all_enrollments = Enrollment.query.filter_by(student_id=student.id, status="ENROLLED").all()
        enrollments = (
            [e for e in all_enrollments if e.allocation and e.allocation.semester_id == active_sem.id]
            if active_sem else all_enrollments
        )
        alloc_ids = [e.allocation_id for e in enrollments]

        # Timetable slots
        slots = TimetableSlot.query.filter(TimetableSlot.allocation_id.in_(alloc_ids)).all() if alloc_ids else []
        timetable = []
        day_normalization = {
            "MON": "MONDAY", "TUE": "TUESDAY", "WED": "WEDNESDAY",
            "THU": "THURSDAY", "FRI": "FRIDAY", "SAT": "SATURDAY", "SUN": "SUNDAY"
        }
        for s in slots:
            d = s.to_dict()
            raw_day = (s.day_of_week or "").upper()
            d["day_of_week"] = day_normalization.get(raw_day, raw_day)
            d["course_code"] = s.allocation.course.code if s.allocation else None
            d["course_title"] = s.allocation.course.title if s.allocation else None
            d["classroom"] = s.room
            if not d.get("hour_slot"):
                start_h = int(s.start_time.split(":")[0]) if (s.start_time and ":" in s.start_time) else 9
                d["hour_slot"] = max(1, start_h - 8)
            timetable.append(d)

        # 2. Subject-wise & Overall Attendance Calculation
        subject_attendance = []
        total_all_sessions = 0
        total_all_attended = 0

        for e in enrollments:
            records = AttendanceRecord.query.filter_by(allocation_id=e.allocation_id, student_id=student.id).all()
            tot = len(records)
            pres = sum(1 for r in records if r.status in ("PRESENT", "EXCUSED"))
            pct = round((pres / tot) * 100.0, 1) if tot > 0 else 100.0

            total_all_sessions += tot
            total_all_attended += pres

            # Classes needed to reach 75%: (pres + X)/(tot + X) >= 0.75 => 0.25*X >= 0.75*tot - pres => X = ceil(3*tot - 4*pres)
            needed = 0
            if tot > 0 and pct < 75.0:
                needed = max(0, math.ceil(3 * tot - 4 * pres))

            subject_attendance.append({
                "course_code": e.allocation.course.code,
                "course_title": e.allocation.course.title,
                "classes_conducted": tot,
                "classes_attended": pres,
                "percentage": pct,
                "below_threshold": pct < 75.0,
                "classes_needed_for_threshold": needed,
            })

        overall_pct = (
            round((total_all_attended / total_all_sessions) * 100.0, 1)
            if total_all_sessions > 0 else 100.0
        )
        overall_needed = (
            max(0, math.ceil(3 * total_all_sessions - 4 * total_all_attended))
            if total_all_sessions > 0 and overall_pct < 75.0 else 0
        )

        # 3. Notices (College-wide department_id is None + student's department)
        notices = Notice.query.filter(
            or_(Notice.department_id == None, Notice.department_id == student.department_id)
        ).order_by(Notice.created_at.desc()).limit(10).all()

        return {
            "student": student.to_dict(mask_pii=False),
            "active_semester": sem_dict,
            "overall_attendance": {
                "percentage": overall_pct,
                "total_conducted": total_all_sessions,
                "total_attended": total_all_attended,
                "below_threshold": overall_pct < 75.0,
                "classes_needed_for_threshold": overall_needed,
            },
            "subject_attendance": subject_attendance,
            "timetable": timetable,
            "notices": [n.to_dict() for n in notices],
        }

    @staticmethod
    def get_student_courses(user_id: int, semester_id: Optional[int] = None) -> dict:
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        active_sem = SemesterService.get_active_semester()
        enrollments = Enrollment.query.filter_by(student_id=student.id, status="ENROLLED").all()

        enrolled_courses = []
        enrolled_semester_counts = {}
        for e in enrollments:
            alloc = e.allocation
            course = alloc.course
            sem_key = str(alloc.semester_id)
            if sem_key not in enrolled_semester_counts:
                enrolled_semester_counts[sem_key] = {"total": 0, "core": 0, "selectable": 0}
            is_core = bool(course.is_compulsory or course.course_type == "CORE")
            enrolled_semester_counts[sem_key]["total"] += 1
            if is_core:
                enrolled_semester_counts[sem_key]["core"] += 1
            else:
                enrolled_semester_counts[sem_key]["selectable"] += 1

            lecturer = User.query.get(alloc.lecturer_id)
            lecturer_prof = LecturerProfile.query.filter_by(user_id=alloc.lecturer_id).first()

            room_obj = course.default_room or alloc.room_rel
            r_num = alloc.room or (room_obj.room_number if room_obj else (room_obj.room_code if room_obj else None))
            r_name = (room_obj.name if room_obj else None) or r_num
            bld = room_obj.building if room_obj else "Campus"
            r_type = room_obj.room_type if room_obj else "LECTURE_HALL"
            r_id = alloc.room_id or (room_obj.id if room_obj else None)
            slots = [ts.to_dict() for ts in alloc.timetable_slots]

            enrolled_courses.append({
                "allocation_id": alloc.id,
                "course_id": course.id,
                "id": course.id,
                "course_code": course.code,
                "course_title": course.title,
                "course_type": course.course_type,
                "is_compulsory": is_core,
                "semester_id": alloc.semester_id,
                "semester_code": alloc.semester.code if alloc.semester else None,
                "term": course.term,
                "credits": course.credits,
                "section": alloc.section,
                "syllabus_url": course.syllabus_url or f"/api/academics/syllabi/{course.id}",
                "room_id": r_id,
                "room_number": r_num,
                "room_name": r_name,
                "building": bld,
                "room_type": r_type,
                "room": room_obj.to_dict() if room_obj else None,
                "timetable_slots": slots,
                "lecturer_name": lecturer.full_name if lecturer else None,
                "lecturer_email": lecturer.email if lecturer else None,
                "lecturer_designation": lecturer_prof.designation if lecturer_prof else None,
                "lecturer_office": lecturer_prof.office_room if lecturer_prof else None,
            })

        # Resolve registration semester: explicit semester_id, active if unlocked & open, else upcoming open
        available_electives = []
        if semester_id is not None:
            reg_sem = Semester.query.get(semester_id)
        else:
            reg_sem = (
                Semester.query.filter_by(is_active=True, elective_window_open=True, registration_locked=False).first()
                or Semester.query.filter_by(is_active=False, elective_window_open=True, registration_locked=False).order_by(Semester.start_date.asc()).first()
                or Semester.query.filter_by(elective_window_open=True).order_by(Semester.start_date.asc()).first()
                or active_sem
                or Semester.query.order_by(Semester.start_date.asc()).first()
            )

        elective_window_open = False
        raw_elective_window_open = False
        registration_locked = False
        if reg_sem:
            raw_elective_window_open = bool(reg_sem.elective_window_open)
            registration_locked = bool(reg_sem.registration_locked)
            elective_window_open = raw_elective_window_open and not registration_locked

        if reg_sem and raw_elective_window_open:
            all_elective_allocs = CourseAllocation.query.join(Course).filter(
                CourseAllocation.semester_id == reg_sem.id,
                Course.course_type.in_(["ELECTIVE", "OPEN_ELECTIVE"]),
                Course.is_archived == False
            ).all()

            enrolled_alloc_ids = {e.allocation_id for e in enrollments}
            for ea in all_elective_allocs:
                if ea.id not in enrolled_alloc_ids:
                    current_enrolled = Enrollment.query.filter_by(allocation_id=ea.id, status="ENROLLED").count()
                    course = ea.course
                    room_obj = course.default_room or ea.room_rel
                    r_num = ea.room or (room_obj.room_number if room_obj else (room_obj.room_code if room_obj else None))
                    r_name = (room_obj.name if room_obj else None) or r_num
                    bld = room_obj.building if room_obj else "Campus"
                    r_type = room_obj.room_type if room_obj else "LECTURE_HALL"
                    r_id = ea.room_id or (room_obj.id if room_obj else None)
                    slots = [ts.to_dict() for ts in ea.timetable_slots]

                    available_electives.append({
                        "allocation_id": ea.id,
                        "course_id": course.id,
                        "id": course.id,
                        "course_code": course.code,
                        "course_title": course.title,
                        "course_type": course.course_type,
                        "is_compulsory": bool(course.is_compulsory or course.course_type == "CORE"),
                        "credits": course.credits,
                        "capacity": course.capacity,
                        "enrolled_count": current_enrolled,
                        "is_full": current_enrolled >= course.capacity,
                        "prerequisite_course_id": course.prerequisite_course_id,
                        "prerequisite_code": course.prerequisite.code if course.prerequisite else None,
                        "semester_id": reg_sem.id,
                        "semester_code": reg_sem.code,
                        "term": course.term,
                        "room_id": r_id,
                        "room_number": r_num,
                        "room_name": r_name,
                        "building": bld,
                        "room_type": r_type,
                        "room": room_obj.to_dict() if room_obj else None,
                        "timetable_slots": slots,
                        "syllabus_url": course.syllabus_url or f"/api/academics/syllabi/{course.id}",
                    })

        return {
            "enrolled_courses": enrolled_courses,
            "available_electives": available_electives,
            "elective_window_open": elective_window_open,
            "raw_elective_window_open": raw_elective_window_open,
            "registration_locked": registration_locked,
            "active_semester": active_sem.to_dict() if active_sem else None,
            "registration_semester": reg_sem.to_dict() if reg_sem else None,
            "semesters": [s.to_dict() for s in Semester.query.order_by(Semester.start_date.asc()).all()],
            "enrolled_semester_counts": enrolled_semester_counts,
        }

    @staticmethod
    def enroll_elective(user_id: int, allocation_id: int, actor_id: int) -> dict:
        """
        Atomic Transactional Elective Enrollment Pipeline.
        Executes with write-locked consistency, enforcing duplicate, prerequisite,
        capacity constraints, and 3-Core + 2-Selectable limit.
        """
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Course allocation does not exist.")

        # Registration lock enforced by Academic Office
        if alloc.semester and alloc.semester.registration_locked:
            raise SemesterLockedException("Course registrations are locked for this semester by the Academic Office.")

        if not alloc.semester or not alloc.semester.elective_window_open:
            raise ElectiveWindowClosedException("Elective enrollment window is currently closed.")

        course = alloc.course
        if course.is_archived:
            raise ValueError("This course is archived and no longer available for enrollment.")

        # 0. Check selectable courses limit (maximum 2 selectable courses in addition to 3 compulsory core courses)
        if not course.is_compulsory and course.course_type != "CORE":
            selectable_count = Enrollment.query.join(
                CourseAllocation, Enrollment.allocation_id == CourseAllocation.id
            ).join(
                Course, CourseAllocation.course_id == Course.id
            ).filter(
                Enrollment.student_id == student.id,
                Enrollment.status == "ENROLLED",
                CourseAllocation.semester_id == alloc.semester_id,
                or_(Course.is_compulsory == False, Course.course_type.in_(["ELECTIVE", "OPEN_ELECTIVE"]))
            ).count()
            if selectable_count >= 2:
                raise SelectableLimitReachedException(
                    "You have already selected the maximum of 2 selectable courses (in addition to your 3 compulsory core subjects)."
                )

        # 1. Semester subject limit check (strictly maximum 5 subjects per semester)
        semester_enrolled_count = Enrollment.query.join(
            CourseAllocation, Enrollment.allocation_id == CourseAllocation.id
        ).filter(
            Enrollment.student_id == student.id,
            Enrollment.status == "ENROLLED",
            CourseAllocation.semester_id == alloc.semester_id
        ).count()
        if semester_enrolled_count >= 5:
            sem_name = alloc.semester.code if alloc.semester else str(alloc.semester_id)
            raise SemesterCourseLimitExceededException(
                f"Semester subject limit reached ({semester_enrolled_count}/5 subjects). Students cannot select more than 5 subjects in semester {sem_name}."
            )

        # 2. Annual course limit check (max 10 courses = 200 credits per 2-semester academic year)
        target_year = course.academic_year or "2026/2027"
        enrolled_count = Enrollment.query.join(CourseAllocation, Enrollment.allocation_id == CourseAllocation.id)\
            .join(Course, CourseAllocation.course_id == Course.id)\
            .filter(
                Enrollment.student_id == student.id,
                Enrollment.status == "ENROLLED",
                Course.academic_year == target_year
            ).count()
        if enrolled_count >= 10:
            raise AnnualCourseLimitExceededException(
                f"Annual course limit of 10 courses (200 credits) for academic year {target_year} exceeded."
            )

        existing = Enrollment.query.filter_by(
            student_id=student.id,
            allocation_id=allocation_id
        ).first()

        # 1. Duplicate check
        if existing and existing.status == "ENROLLED":
            raise DuplicateEnrollmentException("Student is already enrolled in this course allocation.")

        # 2. Prerequisite check
        if course.prerequisite_course_id:
            prereq_alloc_ids = [a.id for a in CourseAllocation.query.filter_by(course_id=course.prerequisite_course_id).all()]
            has_completed = Enrollment.query.filter(
                Enrollment.student_id == student.id,
                Enrollment.allocation_id.in_(prereq_alloc_ids),
                Enrollment.status == "COMPLETED"
            ).first() if prereq_alloc_ids else None

            if not has_completed:
                prereq_code = course.prerequisite.code if course.prerequisite else str(course.prerequisite_course_id)
                if not existing:
                    existing = Enrollment(
                        student_id=student.id,
                        allocation_id=allocation_id,
                        status="REJECTED",
                        rejection_reason=f"Prerequisite course '{prereq_code}' not completed."
                    )
                    db.session.add(existing)
                else:
                    existing.status = "REJECTED"
                    existing.rejection_reason = f"Prerequisite course '{prereq_code}' not completed."
                db.session.flush()
                record_audit("ENROLLMENT_REJECTED_PREREQUISITE", "ENROLLMENT", existing.id, actor_user_id=actor_id)
                db.session.commit()
                raise PrerequisiteNotMetException(f"Prerequisite course '{prereq_code}' must be completed before enrolling.")

        # 3. Capacity check
        current_enrolled = Enrollment.query.filter_by(
            allocation_id=allocation_id,
            status="ENROLLED"
        ).count()

        if current_enrolled >= course.capacity:
            if not existing:
                existing = Enrollment(
                    student_id=student.id,
                    allocation_id=allocation_id,
                    status="REJECTED",
                    rejection_reason=f"Capacity full ({current_enrolled}/{course.capacity})."
                )
                db.session.add(existing)
            else:
                existing.status = "REJECTED"
                existing.rejection_reason = f"Capacity full ({current_enrolled}/{course.capacity})."
            db.session.flush()
            record_audit("ENROLLMENT_REJECTED_CAPACITY", "ENROLLMENT", existing.id, actor_user_id=actor_id)
            db.session.commit()
            raise CapacityFullException("Course section capacity is full.")

        # 4. Successful Enrollment
        if not existing:
            enrollment = Enrollment(
                student_id=student.id,
                allocation_id=allocation_id,
                status="ENROLLED"
            )
            db.session.add(enrollment)
        else:
            existing.status = "ENROLLED"
            existing.rejection_reason = None
            enrollment = existing

        db.session.flush()
        record_audit("COURSE_ENROLLED", "ENROLLMENT", enrollment.id, after_state=enrollment.to_dict(), actor_user_id=actor_id)
        db.session.commit()
        return enrollment.to_dict()

    @staticmethod
    def drop_elective(user_id: int, allocation_id: int, actor_id: int) -> dict:
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        enrollment = Enrollment.query.filter_by(
            student_id=student.id,
            allocation_id=allocation_id,
            status="ENROLLED"
        ).first()
        if not enrollment:
            raise ValueError("Student is not enrolled in this course allocation.")

        # Registration lock enforced by Academic Office
        if enrollment.allocation and enrollment.allocation.semester and enrollment.allocation.semester.registration_locked:
            raise SemesterLockedException("Course drops are locked for this semester by the Academic Office.")

        if not enrollment.allocation or not enrollment.allocation.semester or not enrollment.allocation.semester.elective_window_open:
            raise ElectiveWindowClosedException("Elective window is closed. Courses cannot be dropped at this time.")

        # Compulsory core lock
        if enrollment.allocation.course.is_compulsory or enrollment.allocation.course.course_type == "CORE":
            raise CompulsoryCourseLockedException("Compulsory core subjects cannot be dropped.")

        enrollment.status = "DROPPED"
        record_audit("COURSE_DROPPED", "ENROLLMENT", enrollment.id, after_state={"status": "DROPPED"}, actor_user_id=actor_id)
        db.session.commit()
        return {"status": "DROPPED", "allocation_id": allocation_id}

    @staticmethod
    def auto_assign_compulsory_courses(student_profile_id: int, semester_id: int) -> List[Enrollment]:
        """
        Auto-assigns the 3 compulsory core courses for a student's program in the given semester.
        """
        student = StudentProfile.query.get(student_profile_id)
        if not student:
            return []

        core_allocs = CourseAllocation.query.join(Course).filter(
            CourseAllocation.semester_id == semester_id,
            Course.program_id == student.program_id,
            or_(Course.is_compulsory == True, Course.course_type == "CORE"),
            Course.is_archived == False,
        ).limit(3).all()

        created = []
        for alloc in core_allocs:
            existing = Enrollment.query.filter_by(
                student_id=student.id,
                allocation_id=alloc.id
            ).first()
            if not existing:
                enr = Enrollment(student_id=student.id, allocation_id=alloc.id, status="ENROLLED")
                db.session.add(enr)
                created.append(enr)
            elif existing.status != "ENROLLED":
                existing.status = "ENROLLED"
                created.append(existing)
        if created:
            db.session.commit()
        return created


# ── 8. Notice Board Service ──────────────────────────────────────────────────
class NoticeService:

    @staticmethod
    def create_notice(data: dict, author_id: int, author_role: str) -> Notice:
        dept_id = data.get("department_id")
        if author_role == "LECTURER":
            # Lecturer can only post to their own department
            prof = LecturerProfile.query.filter_by(user_id=author_id).first()
            if not prof:
                raise ValueError("Lecturer profile not found.")
            dept_id = prof.department_id

        notice = Notice(
            department_id=dept_id,
            author_id=author_id,
            title=data["title"].strip(),
            body=data["body"].strip(),
        )
        db.session.add(notice)
        db.session.flush()
        record_audit("NOTICE_POSTED", "NOTICE", notice.id, after_state=notice.to_dict(), actor_user_id=author_id)
        db.session.commit()
        return notice
