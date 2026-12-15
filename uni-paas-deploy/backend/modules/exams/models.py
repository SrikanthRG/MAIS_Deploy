"""
backend/modules/exams/models.py
SQLAlchemy 2.0 ORM models for Examinations.
"""
from datetime import datetime, date
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Date, Float, ForeignKey, Text, UniqueConstraint
)
from sqlalchemy.orm import relationship
from core.database import db


class ExamSchedule(db.Model):
    __tablename__ = "exam_schedules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id"), nullable=False)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True)
    exam_date = Column(Date, nullable=False)
    start_time = Column(String(10), nullable=False)  # HH:MM
    end_time = Column(String(10), nullable=False)    # HH:MM
    room = Column(String(50), nullable=False)
    exam_type = Column(String(20), nullable=False)  # INTERNAL, END_SEMESTER, PRACTICAL

    room_rel = relationship("Room", foreign_keys=[room_id], lazy="joined")
    allocation = relationship("CourseAllocation", foreign_keys=[allocation_id], lazy="joined")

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
                "room_type": "EXAM_HALL",
                "capacity": 50,
                "facilities": [],
            }
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "exam_date": self.exam_date.isoformat() if self.exam_date else None,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "room_id": self.room_id,
            "room": room_data,
            "classroom": self.room,
            "exam_type": self.exam_type,
        }


class AssessmentComponent(db.Model):
    __tablename__ = "assessment_components"

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(100), nullable=False)
    component_type = Column(String(20), nullable=False)  # INTERNAL, EXTERNAL, PRACTICAL
    weight_percent = Column(Float, nullable=False)
    max_score = Column(Float, nullable=False)

    marks = relationship("StudentMark", back_populates="component", cascade="all, delete-orphan")
    allocation = relationship("CourseAllocation", foreign_keys=[allocation_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "title": self.title,
            "component_type": self.component_type,
            "weight_percent": self.weight_percent,
            "max_score": self.max_score,
        }


class StudentMark(db.Model):
    __tablename__ = "student_marks"
    __table_args__ = (UniqueConstraint("component_id", "student_id", name="uq_mark_component_student"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    component_id = Column(Integer, ForeignKey("assessment_components.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False, index=True)
    raw_score = Column(Float, nullable=False)
    moderated_score = Column(Float, nullable=True)
    state = Column(String(20), nullable=False, default="DRAFT")  # DRAFT, LOCKED, MODERATED, PUBLISHED
    entered_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    locked_at = Column(DateTime, nullable=True)
    moderated_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    component = relationship("AssessmentComponent", back_populates="marks", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "component_id": self.component_id,
            "component_title": self.component.title if self.component else None,
            "student_id": self.student_id,
            "raw_score": self.raw_score,
            "moderated_score": self.moderated_score,
            "state": self.state,
            "entered_by": self.entered_by,
            "locked_at": self.locked_at.isoformat() if self.locked_at else None,
            "moderated_by": self.moderated_by,
        }


class SemesterResult(db.Model):
    __tablename__ = "semester_results"
    __table_args__ = (UniqueConstraint("student_id", "semester_id", name="uq_result_student_semester"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False)
    semester_id = Column(Integer, ForeignKey("semesters.id"), nullable=False)
    sgpa = Column(Float, nullable=False)
    cgpa = Column(Float, nullable=False)
    total_credits_earned = Column(Integer, nullable=False)
    result_status = Column(String(20), nullable=False)  # PASS, ARREAR, WITHHELD
    is_published = Column(Boolean, nullable=False, default=False)
    published_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    published_at = Column(DateTime, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "semester_id": self.semester_id,
            "sgpa": self.sgpa,
            "cgpa": self.cgpa,
            "total_credits_earned": self.total_credits_earned,
            "result_status": self.result_status,
            "is_published": self.is_published,
            "published_at": self.published_at.isoformat() if self.published_at else None,
        }


class VerificationRequest(db.Model):
    __tablename__ = "verification_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    verification_code = Column(String(64), unique=True, nullable=False)
    student_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False)
    requester_org = Column(String(255), nullable=False)
    requester_email = Column(String(255), nullable=False)
    status = Column(String(20), nullable=False, default="PENDING")  # PENDING, VERIFIED, REJECTED
    verified_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    verified_at = Column(DateTime, nullable=True)

    student = relationship("StudentProfile", foreign_keys=[student_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "verification_code": self.verification_code,
            "student_id": self.student_id,
            "requester_org": self.requester_org,
            "requester_email": self.requester_email,
            "status": self.status,
            "verified_by": self.verified_by,
            "remarks": self.remarks,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "verified_at": self.verified_at.isoformat() if self.verified_at else None,
        }


# =============================================================================
# EXTENDED EXAMS & COURSEWORK MODELS
# =============================================================================

class Assignment(db.Model):
    __tablename__ = "assignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    max_score = Column(Float, nullable=False, default=100.0)
    weight_percent = Column(Float, nullable=False, default=10.0)
    hard_deadline = Column(DateTime, nullable=False)
    late_penalty_pct = Column(Float, nullable=False, default=10.0)
    allowed_file_types = Column(String(100), nullable=False, default=".pdf,.zip")
    max_size_mb = Column(Integer, nullable=False, default=10)
    rubric_json = Column(Text, default="{}")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    allocation = relationship("CourseAllocation", lazy="joined")
    submissions = relationship("AssignmentSubmission", back_populates="assignment", cascade="all, delete-orphan", lazy="select")

    def to_dict(self):
        import json
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "course_code": self.allocation.course.code if self.allocation and self.allocation.course else None,
            "course_title": self.allocation.course.title if self.allocation and self.allocation.course else None,
            "title": self.title,
            "description": self.description,
            "max_score": self.max_score,
            "weight_percent": self.weight_percent,
            "hard_deadline": self.hard_deadline.isoformat() if self.hard_deadline else None,
            "late_penalty_pct": self.late_penalty_pct,
            "allowed_file_types": self.allowed_file_types,
            "max_size_mb": self.max_size_mb,
            "rubric": json.loads(self.rubric_json or "{}"),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AssignmentSubmission(db.Model):
    __tablename__ = "assignment_submissions"
    __table_args__ = (UniqueConstraint("assignment_id", "student_id", name="uq_assignment_submission"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    file_path = Column(String(500), nullable=False)
    submitted_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    similarity_score = Column(Float, default=0.0)
    grade = Column(Float, nullable=True)
    feedback = Column(Text, nullable=True)
    is_late = Column(Boolean, nullable=False, default=False)
    graded_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    assignment = relationship("Assignment", back_populates="submissions", lazy="joined")
    student = relationship("StudentProfile", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "assignment_id": self.assignment_id,
            "assignment_title": self.assignment.title if self.assignment else None,
            "student_id": self.student_id,
            "student_roll": self.student.roll_number if self.student else None,
            "file_path": self.file_path,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "similarity_score": self.similarity_score,
            "grade": self.grade,
            "feedback": self.feedback,
            "is_late": self.is_late,
            "graded_by": self.graded_by,
        }


class Quiz(db.Model):
    __tablename__ = "quizzes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=False)
    time_limit_minutes = Column(Integer, nullable=False, default=30)
    passing_score = Column(Float, nullable=False, default=50.0)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    allocation = relationship("CourseAllocation", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "course_code": self.allocation.course.code if self.allocation and self.allocation.course else None,
            "title": self.title,
            "time_limit_minutes": self.time_limit_minutes,
            "passing_score": self.passing_score,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class QuizAttempt(db.Model):
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    score = Column(Float, nullable=True)
    max_score = Column(Float, nullable=False, default=100.0)
    answers_json = Column(Text, default="{}")

    quiz = relationship("Quiz", lazy="joined")
    student = relationship("StudentProfile", lazy="joined")

    def to_dict(self):
        import json
        return {
            "id": self.id,
            "quiz_id": self.quiz_id,
            "quiz_title": self.quiz.title if self.quiz else None,
            "student_id": self.student_id,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "score": self.score,
            "max_score": self.max_score,
            "answers": json.loads(self.answers_json or "{}"),
        }


class ExamSlot(db.Model):
    __tablename__ = "exam_slots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    schedule_id = Column(Integer, ForeignKey("exam_schedules.id", ondelete="CASCADE"), nullable=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True)
    invigilator_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    exam_date = Column(Date, nullable=False)
    start_time = Column(String(10), nullable=False)
    end_time = Column(String(10), nullable=False)
    seat_capacity = Column(Integer, nullable=False, default=50)
    is_resit = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    schedule = relationship("ExamSchedule", lazy="joined")
    room = relationship("Room", lazy="joined")
    invigilator = relationship("User", lazy="joined")
    registrations = relationship("ExamRegistration", back_populates="slot", cascade="all, delete-orphan", lazy="select")

    def to_dict(self):
        registered_count = len(self.registrations) if self.registrations else 0
        return {
            "id": self.id,
            "schedule_id": self.schedule_id,
            "course_code": self.schedule.course.code if self.schedule and self.schedule.course else None,
            "course_title": self.schedule.course.title if self.schedule and self.schedule.course else None,
            "room_id": self.room_id,
            "room_code": self.room.room_code if self.room else "TBD",
            "building": self.room.building if self.room else "TBD",
            "invigilator_id": self.invigilator_id,
            "invigilator_name": self.invigilator.full_name if self.invigilator else "Unassigned",
            "exam_date": self.exam_date.isoformat() if self.exam_date else None,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "seat_capacity": self.seat_capacity,
            "registered_count": registered_count,
            "available_seats": max(0, self.seat_capacity - registered_count),
            "is_resit": self.is_resit,
        }


class ExamRegistration(db.Model):
    __tablename__ = "exam_registrations"
    __table_args__ = (UniqueConstraint("slot_id", "student_id", name="uq_exam_registration"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    slot_id = Column(Integer, ForeignKey("exam_slots.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(20), nullable=False, default="REGISTERED")
    registered_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    slot = relationship("ExamSlot", back_populates="registrations", lazy="joined")
    student = relationship("StudentProfile", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "slot_id": self.slot_id,
            "student_id": self.student_id,
            "status": self.status,
            "registered_at": self.registered_at.isoformat() if self.registered_at else None,
            "slot": self.slot.to_dict() if self.slot else None,
        }


class QuestionBankItem(db.Model):
    __tablename__ = "question_bank_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    question_text = Column(Text, nullable=False)
    question_type = Column(String(20), nullable=False, default="MCQ")
    options_json = Column(Text, default="[]")
    correct_answer = Column(Text, nullable=False)
    points = Column(Float, nullable=False, default=1.0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    course = relationship("Course", lazy="joined")

    def to_dict(self):
        import json
        return {
            "id": self.id,
            "course_id": self.course_id,
            "course_code": self.course.code if self.course else None,
            "question_text": self.question_text,
            "question_type": self.question_type,
            "options": json.loads(self.options_json or "[]"),
            "correct_answer": self.correct_answer,
            "points": self.points,
        }


class GradeAppeal(db.Model):
    __tablename__ = "grade_appeals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    mark_id = Column(Integer, ForeignKey("student_marks.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="SUBMITTED")  # SUBMITTED, UNDER_REVIEW, APPROVED, REJECTED
    appeal_window_end = Column(DateTime, nullable=False)
    resolution_notes = Column(Text, nullable=True)
    resolved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    mark = relationship("StudentMark", lazy="joined")
    student = relationship("StudentProfile", lazy="joined")
    resolver = relationship("User", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "mark_id": self.mark_id,
            "component_title": self.mark.component.title if self.mark and self.mark.component else None,
            "current_score": self.mark.raw_score if self.mark else None,
            "student_id": self.student_id,
            "student_roll": self.student.roll_number if self.student else None,
            "reason": self.reason,
            "status": self.status,
            "appeal_window_end": self.appeal_window_end.isoformat() if self.appeal_window_end else None,
            "resolution_notes": self.resolution_notes,
            "resolved_by": self.resolver.full_name if self.resolver else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ThesisTopic(db.Model):
    __tablename__ = "thesis_topics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="CASCADE"), nullable=False)
    supervisor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    max_students = Column(Integer, nullable=False, default=1)
    status = Column(String(20), nullable=False, default="OPEN")  # OPEN, ASSIGNED, COMPLETED
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    department = relationship("Department", lazy="joined")
    supervisor = relationship("User", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "department_id": self.department_id,
            "department_code": self.department.code if self.department else None,
            "supervisor_id": self.supervisor_id,
            "supervisor_name": self.supervisor.full_name if self.supervisor else None,
            "title": self.title,
            "description": self.description,
            "max_students": self.max_students,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ThesisProposal(db.Model):
    __tablename__ = "thesis_proposals"
    __table_args__ = (UniqueConstraint("student_id", name="uq_thesis_proposal_student"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    topic_id = Column(Integer, ForeignKey("thesis_topics.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    supervisor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    proposal_text = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="SUBMITTED")  # SUBMITTED, APPROVED, REJECTED
    submitted_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    approved_at = Column(DateTime, nullable=True)

    topic = relationship("ThesisTopic", lazy="joined")
    student = relationship("StudentProfile", lazy="joined")
    supervisor = relationship("User", lazy="joined")
    milestones = relationship("ThesisMilestone", back_populates="proposal", cascade="all, delete-orphan", lazy="select")
    defense = relationship("ThesisDefense", uselist=False, back_populates="proposal", lazy="select")

    def to_dict(self):
        return {
            "id": self.id,
            "topic_id": self.topic_id,
            "topic_title": self.topic.title if self.topic else None,
            "student_id": self.student_id,
            "student_roll": self.student.roll_number if self.student else None,
            "student_name": self.student.user.full_name if self.student and self.student.user else None,
            "supervisor_id": self.supervisor_id,
            "supervisor_name": self.supervisor.full_name if self.supervisor else None,
            "proposal_text": self.proposal_text,
            "status": self.status,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "approved_at": self.approved_at.isoformat() if self.approved_at else None,
            "milestones": [m.to_dict() for m in self.milestones] if self.milestones else [],
            "defense": self.defense.to_dict() if self.defense else None,
        }


class ThesisMilestone(db.Model):
    __tablename__ = "thesis_milestones"

    id = Column(Integer, primary_key=True, autoincrement=True)
    proposal_id = Column(Integer, ForeignKey("thesis_proposals.id", ondelete="CASCADE"), nullable=False)
    milestone_name = Column(String(100), nullable=False)
    draft_url = Column(String(500), nullable=True)
    review_notes = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="PENDING")  # PENDING, SUBMITTED, ACCEPTED, REVISE
    submitted_at = Column(DateTime, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)

    proposal = relationship("ThesisProposal", back_populates="milestones", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "proposal_id": self.proposal_id,
            "milestone_name": self.milestone_name,
            "draft_url": self.draft_url,
            "review_notes": self.review_notes,
            "status": self.status,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "reviewed_at": self.reviewed_at.isoformat() if self.reviewed_at else None,
        }


class ThesisDefense(db.Model):
    __tablename__ = "thesis_defenses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    proposal_id = Column(Integer, ForeignKey("thesis_proposals.id", ondelete="CASCADE"), nullable=False)
    defense_date = Column(DateTime, nullable=False)
    committee_json = Column(Text, nullable=False, default="[]")
    defense_score = Column(Float, nullable=True)
    passed = Column(Boolean, nullable=True)
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    proposal = relationship("ThesisProposal", back_populates="defense", lazy="joined")

    def to_dict(self):
        import json
        return {
            "id": self.id,
            "proposal_id": self.proposal_id,
            "defense_date": self.defense_date.isoformat() if self.defense_date else None,
            "committee": json.loads(self.committee_json or "[]"),
            "defense_score": self.defense_score,
            "passed": self.passed,
            "remarks": self.remarks,
        }
