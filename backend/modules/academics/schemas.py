"""
backend/modules/academics/schemas.py
Pydantic v2 Request & Response Validation Schemas for Academics Module.
"""
from typing import Optional, List, Literal
from datetime import date, datetime
from pydantic import BaseModel, Field, field_validator


# ── School Schemas ───────────────────────────────────────────────────────────
class SchoolCreateSchema(BaseModel):
    code: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=255)


class SchoolUpdateSchema(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=255)
    is_archived: Optional[bool] = None


# ── Department Schemas ───────────────────────────────────────────────────────
class DepartmentCreateSchema(BaseModel):
    school_id: int
    code: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=255)


class DepartmentUpdateSchema(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=255)
    is_archived: Optional[bool] = None


# ── Program Schemas ──────────────────────────────────────────────────────────
class ProgramCreateSchema(BaseModel):
    department_id: int
    code: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=255)
    level: Literal["UG", "PG"] = "UG"
    duration_semesters: int = Field(..., ge=1, le=10)
    total_credits_required: int = Field(..., ge=20, le=300)
    grading_regulation: Optional[str] = None


class ProgramUpdateSchema(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=255)
    duration_semesters: Optional[int] = Field(None, ge=1, le=10)
    total_credits_required: Optional[int] = Field(None, ge=20, le=300)
    grading_regulation: Optional[str] = None
    is_archived: Optional[bool] = None


# ── Course Schemas ───────────────────────────────────────────────────────────
class CourseCreateSchema(BaseModel):
    department_id: int
    program_id: Optional[int] = 1
    code: str = Field(..., min_length=2, max_length=50)
    title: str = Field(..., min_length=2, max_length=255)
    credits: int = Field(..., ge=1, le=60)
    course_type: Literal["CORE", "ELECTIVE", "OPEN_ELECTIVE", "PRACTICAL"] = "CORE"
    capacity: int = Field(..., ge=1, le=500)
    prerequisite_course_id: Optional[int] = None
    syllabus_url: Optional[str] = None
    is_open_elective: Optional[bool] = False


class CourseUpdateSchema(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=255)
    credits: Optional[int] = Field(None, ge=1, le=60)
    capacity: Optional[int] = Field(None, ge=1, le=500)
    prerequisite_course_id: Optional[int] = None
    syllabus_url: Optional[str] = None
    is_archived: Optional[bool] = None


# ── Semester Schemas ─────────────────────────────────────────────────────────
class SemesterCreateSchema(BaseModel):
    code: str = Field(..., min_length=2, max_length=50)
    start_date: date
    end_date: date
    is_active: bool = False

    @field_validator("end_date")
    @classmethod
    def validate_dates(cls, v, values):
        if "start_date" in values.data and v <= values.data["start_date"]:
            raise ValueError("end_date must be after start_date")
        return v


class ElectiveWindowSchema(BaseModel):
    elective_window_open: bool
    elective_window_start: Optional[datetime] = None
    elective_window_end: Optional[datetime] = None
    registration_locked: Optional[bool] = None


class RegistrationLockSchema(BaseModel):
    registration_locked: bool


# ── Student Admission Update ─────────────────────────────────────────────────
class StudentAdmissionUpdateSchema(BaseModel):
    program_id: Optional[int] = None
    current_semester: Optional[int] = Field(None, ge=1, le=12)
    advisor_lecturer_id: Optional[int] = None
    academic_status: Optional[Literal["ACTIVE", "SUSPENDED", "GRADUATED", "WITHDRAWN"]] = None


# ── Allocation Schemas ───────────────────────────────────────────────────────
class AllocationCreateSchema(BaseModel):
    course_id: int
    semester_id: int
    lecturer_id: int
    section: str = Field("A", min_length=1, max_length=10)


# ── Master Timetable Schemas ─────────────────────────────────────────────────
class TimetableSlotCreateSchema(BaseModel):
    allocation_id: int
    room: str = Field(..., min_length=1, max_length=50)
    day_of_week: Literal["MON", "TUE", "WED", "THU", "FRI", "SAT"]
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    slot_type: Literal["LECTURE", "LAB", "TUTORIAL"] = "LECTURE"

    @field_validator("end_time")
    @classmethod
    def validate_times(cls, v, values):
        if "start_time" in values.data and v <= values.data["start_time"]:
            raise ValueError("end_time must be strictly after start_time")
        return v


# ── Attendance Schemas ───────────────────────────────────────────────────────
class AttendanceUnlockSchema(BaseModel):
    allocation_id: int
    session_date: date
    hour_slot: int = Field(..., ge=1, le=10)
    reason: str = Field(..., min_length=5)


class AttendanceRecordItemSchema(BaseModel):
    student_id: int
    status: Literal["PRESENT", "ABSENT", "EXCUSED"]


class AttendanceMarkSchema(BaseModel):
    session_date: date
    hour_slot: int = Field(1, ge=1, le=10)
    records: List[AttendanceRecordItemSchema]


# ── Notice Schemas ───────────────────────────────────────────────────────────
class NoticeCreateSchema(BaseModel):
    department_id: Optional[int] = None
    title: str = Field(..., min_length=3, max_length=255)
    body: str = Field(..., min_length=5)


# ── Student Enrollment Schemas ───────────────────────────────────────────────
class StudentEnrollSchema(BaseModel):
    allocation_id: int


class StudentDropSchema(BaseModel):
    allocation_id: int


# ── Advisor Request Review Schema ────────────────────────────────────────────
class AdvisorRequestReviewSchema(BaseModel):
    status: Literal["APPROVED", "REJECTED"]
    reviewer_notes: Optional[str] = Field(None, max_length=1000)
