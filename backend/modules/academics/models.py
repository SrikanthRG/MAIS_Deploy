"""
backend/modules/academics/models.py
SQLAlchemy 2.0 ORM models for Academics.
"""
from datetime import datetime, date
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Date, ForeignKey, Text, UniqueConstraint
)
from sqlalchemy.orm import relationship
from core.database import db
from core.crypto import EncryptedString, mask_sensitive


class School(db.Model):
    __tablename__ = "schools"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(50), unique=True, nullable=False)
    name = Column(String(255), nullable=False)
    is_archived = Column(Boolean, nullable=False, default=False)

    departments = relationship("Department", back_populates="school", lazy="select")

    def to_dict(self):
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "is_archived": self.is_archived,
        }


class Department(db.Model):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=False)
    code = Column(String(50), unique=True, nullable=False)
    name = Column(String(255), nullable=False)
    is_archived = Column(Boolean, nullable=False, default=False)

    school = relationship("School", back_populates="departments", lazy="joined")
    programs = relationship("Program", back_populates="department", lazy="select")
    courses = relationship("Course", back_populates="department", lazy="select")

    def to_dict(self):
        return {
            "id": self.id,
            "school_id": self.school_id,
            "school_name": self.school.name if self.school else None,
            "code": self.code,
            "name": self.name,
            "is_archived": self.is_archived,
        }


class Program(db.Model):
    __tablename__ = "programs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    code = Column(String(50), unique=True, nullable=False)
    name = Column(String(255), nullable=False)
    level = Column(String(10), nullable=False)  # UG, PG
    duration_semesters = Column(Integer, nullable=False)
    total_credits_required = Column(Integer, nullable=False)
    grading_regulation = Column(Text, nullable=True)  # JSON config
    is_archived = Column(Boolean, nullable=False, default=False)

    department = relationship("Department", back_populates="programs", lazy="joined")
    students = relationship("StudentProfile", back_populates="program", lazy="select")
    courses = relationship("Course", back_populates="program", lazy="select")

    def to_dict(self):
        compulsory = [c.to_dict() for c in (self.courses or []) if (c.is_compulsory or c.course_type == "CORE") and not c.is_archived]
        selectable = [c.to_dict() for c in (self.courses or []) if not (c.is_compulsory or c.course_type == "CORE") and not c.is_archived]
        return {
            "id": self.id,
            "department_id": self.department_id,
            "department_code": self.department.code if self.department else None,
            "department_name": self.department.name if self.department else None,
            "code": self.code,
            "name": self.name,
            "level": self.level,
            "duration_semesters": self.duration_semesters,
            "total_credits_required": self.total_credits_required,
            "grading_regulation": self.grading_regulation,
            "is_archived": self.is_archived,
            "course_count": len(self.courses or []),
            "core_count": len(compulsory),
            "elective_count": len(selectable),
            "compulsory_courses": compulsory,
            "selectable_courses": selectable,
        }


class Semester(db.Model):
    __tablename__ = "semesters"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(50), unique=True, nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    is_active = Column(Boolean, nullable=False, default=False)
    registration_locked = Column(Boolean, nullable=False, default=False)
    elective_window_open = Column(Boolean, nullable=False, default=False)
    elective_window_start = Column(DateTime, nullable=True)
    elective_window_end = Column(DateTime, nullable=True)

    allocations = relationship("CourseAllocation", back_populates="semester", lazy="select")

    def to_dict(self):
        return {
            "id": self.id,
            "code": self.code,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "is_active": self.is_active,
            "registration_locked": bool(self.registration_locked),
            "elective_window_open": self.elective_window_open,
            "elective_window_start": self.elective_window_start.isoformat() if self.elective_window_start else None,
            "elective_window_end": self.elective_window_end.isoformat() if self.elective_window_end else None,
        }


class StudentProfile(db.Model):
    __tablename__ = "student_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    roll_number = Column(String(50), unique=True, nullable=False, index=True)
    program_id = Column(Integer, ForeignKey("programs.id"), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False, index=True)
    batch_year = Column(Integer, nullable=False)
    current_semester = Column(Integer, nullable=False)
    advisor_lecturer_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    academic_status = Column(String(20), nullable=False, default="ACTIVE")
    dob_enc = Column(EncryptedString, nullable=True)
    address_enc = Column(EncryptedString, nullable=True)
    study_group = Column(String(50), nullable=True, default="1-INF-A")

    program = relationship("Program", back_populates="students", lazy="joined")
    department = relationship("Department", lazy="joined")
    user = relationship("User", foreign_keys=[user_id], lazy="joined")
    enrollments = relationship("Enrollment", back_populates="student", cascade="all, delete-orphan")
    attendance_records = relationship("AttendanceRecord", back_populates="student", cascade="all, delete-orphan")

    def to_dict(self, mask_pii: bool = True):
        roll = mask_sensitive(self.roll_number) if mask_pii else self.roll_number
        dob = "***CONFIDENTIAL***" if (mask_pii and self.dob_enc) else self.dob_enc
        addr = "***CONFIDENTIAL***" if (mask_pii and self.address_enc) else self.address_enc

        return {
            "id": self.id,
            "user_id": self.user_id,
            "roll_number": roll,
            "program_id": self.program_id,
            "program_code": self.program.code if self.program else None,
            "department_id": self.department_id,
            "department_code": self.department.code if self.department else None,
            "batch_year": self.batch_year,
            "current_semester": self.current_semester,
            "advisor_lecturer_id": self.advisor_lecturer_id,
            "academic_status": self.academic_status,
            "dob": dob,
            "address": addr,
            "study_group": self.study_group or "1-INF-A",
        }


class LecturerProfile(db.Model):
    __tablename__ = "lecturer_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    staff_code = Column(String(50), unique=True, nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    designation = Column(String(100), nullable=False)
    office_room = Column(String(50), nullable=True)

    department = relationship("Department", lazy="joined")
    user = relationship("User", foreign_keys=[user_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "staff_code": self.staff_code,
            "department_id": self.department_id,
            "department_code": self.department.code if self.department else None,
            "designation": self.designation,
            "office_room": self.office_room,
        }


class Course(db.Model):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False, index=True)
    program_id = Column(Integer, ForeignKey("programs.id"), nullable=True)
    code = Column(String(50), unique=True, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    credits = Column(Integer, nullable=False)
    course_type = Column(String(20), nullable=False)  # CORE, ELECTIVE, PRACTICAL
    capacity = Column(Integer, nullable=False)
    prerequisite_course_id = Column(Integer, ForeignKey("courses.id"), nullable=True)
    syllabus_url = Column(Text, nullable=True)
    is_archived = Column(Boolean, nullable=False, default=False)
    abbreviation = Column(String(50), nullable=True)
    academic_year = Column(String(50), nullable=True, default="2026/2027")
    term = Column(String(10), nullable=True, default="WT")
    language = Column(String(20), nullable=True, default="SK")
    is_open_elective = Column(Boolean, nullable=False, default=False)
    is_compulsory = Column(Boolean, nullable=False, default=False)
    default_room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True)
    default_room_number = Column(String(50), nullable=True)

    department = relationship("Department", back_populates="courses", lazy="joined")
    program = relationship("Program", back_populates="courses", lazy="joined")
    prerequisite = relationship("Course", remote_side=[id], lazy="joined")
    default_room = relationship("Room", foreign_keys=[default_room_id], lazy="joined")
    allocations = relationship("CourseAllocation", back_populates="course", lazy="select")

    def to_dict(self):
        room_obj = self.default_room
        room_id = self.default_room_id or (room_obj.id if room_obj else None)
        room_number = self.default_room_number or (room_obj.room_number if room_obj else (room_obj.room_code if room_obj else None))
        room_name = (room_obj.name if room_obj else None) or room_number
        building = room_obj.building if room_obj else None
        room_type = room_obj.room_type if room_obj else None

        lecturer_id = None
        lecturer_name = None
        lecturer_email = None
        slots = []
        if self.allocations:
            first_alloc = self.allocations[0]
            if first_alloc.lecturer:
                lecturer_id = first_alloc.lecturer_id
                lecturer_name = first_alloc.lecturer.full_name
                lecturer_email = first_alloc.lecturer.email
            if not room_id and first_alloc.room_id:
                room_id = first_alloc.room_id
                if first_alloc.room_rel:
                    room_number = first_alloc.room_rel.room_number or first_alloc.room_rel.room_code
                    room_name = first_alloc.room_rel.name or room_number
                    building = first_alloc.room_rel.building
                    room_type = first_alloc.room_rel.room_type
                elif first_alloc.room:
                    room_number = first_alloc.room
                    room_name = first_alloc.room

            for alloc in self.allocations:
                if alloc.timetable_slots:
                    for ts in alloc.timetable_slots:
                        slots.append(ts.to_dict())

        return {
            "id": self.id,
            "department_id": self.department_id,
            "program_id": self.program_id,
            "program_code": self.program.code if self.program else None,
            "program_name": self.program.name if self.program else None,
            "code": self.code,
            "title": self.title,
            "credits": self.credits,
            "course_type": self.course_type,
            "is_compulsory": bool(self.is_compulsory or self.course_type == "CORE"),
            "capacity": self.capacity,
            "prerequisite_course_id": self.prerequisite_course_id,
            "prerequisite_code": self.prerequisite.code if self.prerequisite else None,
            "syllabus_url": self.syllabus_url,
            "is_archived": self.is_archived,
            "abbreviation": self.abbreviation,
            "academic_year": self.academic_year,
            "term": self.term,
            "language": self.language,
            "is_open_elective": self.is_open_elective,
            "room_id": room_id,
            "room_number": room_number,
            "room_name": room_name,
            "building": building,
            "room_type": room_type,
            "lecturer_id": lecturer_id,
            "lecturer_name": lecturer_name,
            "lecturer_email": lecturer_email,
            "timetable_slots": slots,
        }


class CourseAllocation(db.Model):
    __tablename__ = "course_allocations"
    __table_args__ = (UniqueConstraint("course_id", "semester_id", "section", name="uq_course_semester_section"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False, index=True)
    semester_id = Column(Integer, ForeignKey("semesters.id"), nullable=False, index=True)
    lecturer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    section = Column(String(10), nullable=False, default="A")
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True)
    room = Column(String(50), nullable=True)

    course = relationship("Course", back_populates="allocations", lazy="joined")
    semester = relationship("Semester", back_populates="allocations", lazy="joined")
    lecturer = relationship("User", foreign_keys=[lecturer_id], lazy="joined")
    room_rel = relationship("Room", foreign_keys=[room_id], lazy="joined")
    enrollments = relationship("Enrollment", back_populates="allocation", lazy="select")
    timetable_slots = relationship("TimetableSlot", back_populates="allocation", cascade="all, delete-orphan")

    def to_dict(self):
        room_data = None
        if self.room_rel:
            room_data = self.room_rel.to_dict()
        elif self.room:
            room_data = {
                "id": self.room_id,
                "room_code": self.room,
                "room_number": self.room,
                "name": self.room,
                "building": "Campus",
                "room_type": "LECTURE_HALL",
                "capacity": 30,
                "facilities": [],
            }
        r_num = self.room or (self.room_rel.room_number if self.room_rel else (self.room_rel.room_code if self.room_rel else None))
        return {
            "id": self.id,
            "allocation_id": self.id,
            "course_id": self.course_id,
            "course_code": self.course.code if self.course else None,
            "course_title": self.course.title if self.course else None,
            "program_code": self.course.program.code if (self.course and self.course.program) else "TUKE",
            "semester_id": self.semester_id,
            "semester_code": self.semester.code if self.semester else None,
            "lecturer_id": self.lecturer_id,
            "lecturer_name": self.lecturer.full_name if self.lecturer else None,
            "section": self.section,
            "room_id": self.room_id,
            "room_number": r_num,
            "room": room_data,
            "enrolled_count": len(self.enrollments) if self.enrollments is not None else 0,
            "course": {
                "id": self.course_id,
                "code": self.course.code if self.course else None,
                "title": self.course.title if self.course else None,
                "credits": self.course.credits if self.course else None,
                "program": {"code": self.course.program.code} if (self.course and self.course.program) else None,
            } if self.course else None,
        }


class Enrollment(db.Model):
    __tablename__ = "enrollments"
    __table_args__ = (UniqueConstraint("student_id", "allocation_id", name="uq_student_allocation"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False, index=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id"), nullable=False)
    status = Column(String(20), nullable=False, default="ENROLLED")  # ENROLLED, DROPPED, COMPLETED, REJECTED
    rejection_reason = Column(Text, nullable=True)
    enrolled_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    student = relationship("StudentProfile", back_populates="enrollments", lazy="joined")
    allocation = relationship("CourseAllocation", back_populates="enrollments", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "allocation_id": self.allocation_id,
            "course_code": self.allocation.course.code if (self.allocation and self.allocation.course) else None,
            "status": self.status,
            "rejection_reason": self.rejection_reason,
            "enrolled_at": self.enrolled_at.isoformat() if self.enrolled_at else None,
        }


class TimetableSlot(db.Model):
    __tablename__ = "timetable_slots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=False)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True)
    room = Column(String(50), nullable=False)
    session_date = Column(Date, nullable=True)
    day_of_week = Column(String(10), nullable=False)  # MON, TUE, WED, THU, FRI, SAT
    start_time = Column(String(10), nullable=False)   # HH:MM
    end_time = Column(String(10), nullable=False)     # HH:MM
    slot_type = Column(String(20), nullable=False)    # LECTURE, LAB, TUTORIAL

    allocation = relationship("CourseAllocation", back_populates="timetable_slots", lazy="joined")
    room_rel = relationship("Room", foreign_keys=[room_id], lazy="joined")

    def to_dict(self):
        room_data = None
        if self.room_rel:
            room_data = self.room_rel.to_dict()
        elif self.room:
            room_data = {
                "id": self.room_id,
                "room_code": self.room,
                "room_number": self.room,
                "name": self.room,
                "building": "Campus",
                "room_type": "LECTURE_HALL",
                "capacity": 30,
                "facilities": [],
            }
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "course_code": self.allocation.course.code if (self.allocation and self.allocation.course) else None,
            "course_title": self.allocation.course.title if (self.allocation and self.allocation.course) else None,
            "room": room_data,
            "classroom": self.room,
            "day_of_week": self.day_of_week,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "slot_type": self.slot_type,
            "room_id": self.room_id,
            "session_date": self.session_date.isoformat() if self.session_date else None,
        }


class AttendanceRecord(db.Model):
    __tablename__ = "attendance_records"
    __table_args__ = (UniqueConstraint("allocation_id", "student_id", "session_date", "hour_slot", name="uq_att_session"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False, index=True)
    session_date = Column(Date, nullable=False)
    hour_slot = Column(Integer, nullable=False)
    status = Column(String(10), nullable=False)  # PRESENT, ABSENT, EXCUSED
    marked_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    marked_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    is_locked = Column(Boolean, nullable=False, default=False)
    unlocked_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    unlock_reason = Column(Text, nullable=True)

    student = relationship("StudentProfile", back_populates="attendance_records", lazy="joined")
    allocation = relationship("CourseAllocation", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "student_id": self.student_id,
            "session_date": self.session_date.isoformat() if self.session_date else None,
            "hour_slot": self.hour_slot,
            "status": self.status,
            "marked_by": self.marked_by,
            "marked_at": self.marked_at.isoformat() if self.marked_at else None,
            "is_locked": self.is_locked,
        }


class Notice(db.Model):
    __tablename__ = "notices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    department = relationship("Department", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "department_id": self.department_id,
            "department_code": self.department.code if self.department else "ALL",
            "author_id": self.author_id,
            "title": self.title,
            "body": self.body,
            "content": self.body,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# =============================================================================
# EXTENDED ACADEMICS DOMAIN MODELS
# =============================================================================

class CourseCorequisite(db.Model):
    __tablename__ = "course_corequisites"
    __table_args__ = (UniqueConstraint("course_id", "corequisite_course_id", name="uq_course_corequisite"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    corequisite_course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    course = relationship("Course", foreign_keys=[course_id], lazy="joined")
    corequisite = relationship("Course", foreign_keys=[corequisite_course_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "course_id": self.course_id,
            "corequisite_course_id": self.corequisite_course_id,
            "corequisite_code": self.corequisite.code if self.corequisite else None,
            "corequisite_title": self.corequisite.title if self.corequisite else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class CurriculumVersion(db.Model):
    __tablename__ = "curriculum_versions"
    __table_args__ = (UniqueConstraint("program_id", "academic_year", "category", name="uq_curriculum_version"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    program_id = Column(Integer, ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    academic_year = Column(String(20), nullable=False)
    category = Column(String(50), nullable=False)  # CORE, ELECTIVE, THESIS
    min_credits = Column(Integer, nullable=False, default=0)
    required_course_codes_json = Column(Text, nullable=False, default="[]")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    program = relationship("Program", lazy="joined")

    def to_dict(self):
        import json
        return {
            "id": self.id,
            "program_id": self.program_id,
            "program_code": self.program.code if self.program else None,
            "academic_year": self.academic_year,
            "category": self.category,
            "min_credits": self.min_credits,
            "required_course_codes": json.loads(self.required_course_codes_json or "[]"),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Room(db.Model):
    __tablename__ = "rooms"

    id = Column(Integer, primary_key=True, autoincrement=True)
    building = Column(String(100), nullable=False)
    room_code = Column(String(50), unique=True, nullable=False)
    room_number = Column(String(50), nullable=True)
    abbreviation = Column(String(50), nullable=True)
    name = Column(String(150), nullable=True)
    room_type = Column(String(50), nullable=False, default="LECTURE_HALL")
    capacity = Column(Integer, nullable=False, default=30)
    seating_capacity = Column(Integer, nullable=False, default=30)
    faculty_id = Column(Integer, ForeignKey("schools.id"), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    equipment_specs_json = Column(Text, default="{}")
    equipment_json = Column(Text, default="[]")
    facilities_json = Column(Text, default="[]")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    faculty = relationship("School", foreign_keys=[faculty_id], lazy="joined")
    department = relationship("Department", foreign_keys=[department_id], lazy="joined")

    def to_dict(self):
        import json
        eq = []
        try:
            if self.equipment_json:
                eq = json.loads(self.equipment_json)
        except Exception:
            eq = []
        fac = []
        try:
            if self.facilities_json:
                fac = json.loads(self.facilities_json)
        except Exception:
            fac = []
        if not fac and eq:
            fac = eq
        fac_code = self.faculty.code if self.faculty else (
            self.department.school.code if (self.department and self.department.school) else None
        )
        fac_name = self.faculty.name if self.faculty else (
            self.department.school.name if (self.department and self.department.school) else None
        )
        return {
            "id": self.id,
            "building": self.building,
            "room_code": self.room_code,
            "room_number": self.room_number or self.room_code,
            "abbreviation": self.abbreviation or self.room_code,
            "name": self.name or f"{self.building} {self.room_code}",
            "room_type": self.room_type or "LECTURE_HALL",
            "capacity": self.capacity or self.seating_capacity or 30,
            "seating_capacity": self.seating_capacity or self.capacity or 30,
            "faculty_id": self.faculty_id,
            "faculty_code": fac_code,
            "faculty_name": fac_name,
            "department_id": self.department_id,
            "department_code": self.department.code if self.department else None,
            "facilities": fac,
            "facilities_json": self.facilities_json or "[]",
            "equipment": eq,
            "equipment_specs": json.loads(self.equipment_specs_json or "{}"),
            "is_active": self.is_active,
        }


class WaitlistEntry(db.Model):
    __tablename__ = "waitlist_entries"
    __table_args__ = (UniqueConstraint("allocation_id", "student_id", name="uq_waitlist_allocation_student"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    position = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False, default="WAITING")  # WAITING, PROMOTED, DROPPED
    requested_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    promoted_at = Column(DateTime, nullable=True)

    allocation = relationship("CourseAllocation", lazy="joined")
    student = relationship("StudentProfile", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "course_code": self.allocation.course.code if self.allocation and self.allocation.course else None,
            "course_title": self.allocation.course.title if self.allocation and self.allocation.course else None,
            "student_id": self.student_id,
            "student_roll": self.student.roll_number if self.student else None,
            "position": self.position,
            "status": self.status,
            "requested_at": self.requested_at.isoformat() if self.requested_at else None,
            "promoted_at": self.promoted_at.isoformat() if self.promoted_at else None,
        }


class CourseSubgroup(db.Model):
    __tablename__ = "course_subgroups"

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(100), nullable=False)
    subgroup_type = Column(String(50), nullable=False)  # LAB, SEMINAR, PROJECT
    capacity = Column(Integer, nullable=False, default=25)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    allocation = relationship("CourseAllocation", lazy="joined")
    room = relationship("Room", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "name": self.name,
            "subgroup_type": self.subgroup_type,
            "capacity": self.capacity,
            "room_id": self.room_id,
            "room_code": self.room.room_code if self.room else None,
        }


class TADelegation(db.Model):
    __tablename__ = "ta_delegations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=False)
    ta_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    permissions_json = Column(Text, nullable=False, default='["MARK_ATTENDANCE","GRADE_LABS"]')
    granted_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    allocation = relationship("CourseAllocation", lazy="joined")
    ta_user = relationship("User", foreign_keys=[ta_user_id], lazy="joined")

    def to_dict(self):
        import json
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "ta_user_id": self.ta_user_id,
            "ta_name": self.ta_user.full_name if self.ta_user else None,
            "ta_email": self.ta_user.email if self.ta_user else None,
            "permissions": json.loads(self.permissions_json or "[]"),
            "granted_by": self.granted_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class LearningMaterial(db.Model):
    __tablename__ = "learning_materials"

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=False)
    week_number = Column(Integer, nullable=False, default=1)
    topic = Column(String(200), nullable=False)
    title = Column(String(255), nullable=False)
    file_url = Column(String(500), nullable=False)
    version = Column(Integer, nullable=False, default=1)
    release_at = Column(DateTime, nullable=True)
    material_type = Column(String(50), nullable=False, default="SLIDES")
    is_hidden = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    allocation = relationship("CourseAllocation", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "week_number": self.week_number,
            "topic": self.topic,
            "title": self.title,
            "file_url": self.file_url,
            "version": self.version,
            "release_at": self.release_at.isoformat() if self.release_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AttendanceQRToken(db.Model):
    __tablename__ = "attendance_qr_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "token_hash": self.token_hash,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "created_by": self.created_by,
        }


class AcademicCalendarEvent(db.Model):
    __tablename__ = "academic_calendar_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    semester_id = Column(Integer, ForeignKey("semesters.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=False)
    event_type = Column(String(50), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    semester = relationship("Semester", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "semester_id": self.semester_id,
            "semester_code": self.semester.code if self.semester else None,
            "title": self.title,
            "event_type": self.event_type,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "description": self.description,
        }


class StudentMaterialCompletion(db.Model):
    __tablename__ = "student_material_completions"
    __table_args__ = (UniqueConstraint("student_id", "material_id", name="uq_student_material"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    material_id = Column(Integer, ForeignKey("learning_materials.id", ondelete="CASCADE"), nullable=False)
    completed_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "material_id": self.material_id,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }
