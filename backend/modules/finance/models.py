"""
backend/modules/finance/models.py
SQLAlchemy 2.0 ORM models for Finance & Student Requests.
"""
from datetime import datetime, date
from sqlalchemy import (
    Column, Integer, String, Boolean, Float, DateTime, Date, ForeignKey, Text, UniqueConstraint
)
from sqlalchemy.orm import relationship
from core.database import db
from core.crypto import EncryptedString, mask_sensitive


class FeeLedger(db.Model):
    __tablename__ = "fee_ledgers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False, index=True)
    semester_id = Column(Integer, ForeignKey("semesters.id"), nullable=False)
    fee_category = Column(String(50), nullable=False)  # TUITION, EXAM, LAB, LIBRARY
    amount_due = Column(Float, nullable=False)
    amount_paid = Column(Float, nullable=False, default=0.0)
    status = Column(String(20), nullable=False, default="UNPAID")  # UNPAID, PARTIAL, PAID, WAIVED
    due_date = Column(Date, nullable=False)

    receipts = relationship("PaymentReceipt", back_populates="ledger", lazy="select")
    student = relationship("StudentProfile", foreign_keys=[student_id], lazy="joined")
    semester = relationship("Semester", foreign_keys=[semester_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "roll_number": self.student.roll_number if self.student else None,
            "semester_id": self.semester_id,
            "semester_code": self.semester.code if self.semester else None,
            "fee_category": self.fee_category,
            "amount_due": self.amount_due,
            "amount_paid": self.amount_paid,
            "balance": round(self.amount_due - self.amount_paid, 2),
            "status": self.status,
            "due_date": self.due_date.isoformat() if self.due_date else None,
        }


class PaymentReceipt(db.Model):
    __tablename__ = "payment_receipts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    receipt_number = Column(String(64), unique=True, nullable=False)
    ledger_id = Column(Integer, ForeignKey("fee_ledgers.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False)
    amount = Column(Float, nullable=False)
    payment_method = Column(String(20), nullable=False)  # UPI, CARD, NETBANKING
    transaction_ref_enc = Column(EncryptedString, nullable=False)
    paid_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    ledger = relationship("FeeLedger", back_populates="receipts", lazy="joined")
    student = relationship("StudentProfile", foreign_keys=[student_id], lazy="joined")

    def to_dict(self, mask_pii: bool = True):
        tx_ref = mask_sensitive(self.transaction_ref_enc) if mask_pii else self.transaction_ref_enc
        return {
            "id": self.id,
            "receipt_number": self.receipt_number,
            "ledger_id": self.ledger_id,
            "student_id": self.student_id,
            "roll_number": self.student.roll_number if self.student else None,
            "fee_category": self.ledger.fee_category if self.ledger else None,
            "amount": self.amount,
            "payment_method": self.payment_method,
            "transaction_ref": tx_ref,
            "paid_at": self.paid_at.isoformat() if self.paid_at else None,
        }


class StudentRequest(db.Model):
    __tablename__ = "student_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False, index=True)
    request_type = Column(String(50), nullable=False)  # BONAFIDE, REVALUATION, DUPLICATE_ID, LEAVE
    target_role = Column(String(50), nullable=False)   # LECTURER, ACADEMIC_OFFICE, FINANCE
    details = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="SUBMITTED")  # SUBMITTED, APPROVED, REJECTED, COMPLETED
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewer_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    student = relationship("StudentProfile", foreign_keys=[student_id], lazy="joined")
    reviewer = relationship("User", foreign_keys=[reviewed_by], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "roll_number": self.student.roll_number if self.student else None,
            "student_name": self.student.user.full_name if (self.student and self.student.user) else None,
            "request_type": self.request_type,
            "target_role": self.target_role,
            "details": self.details,
            "status": self.status,
            "reviewed_by": self.reviewed_by,
            "reviewer_name": self.reviewer.full_name if self.reviewer else None,
            "reviewer_notes": self.reviewer_notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


# =============================================================================
# EXTENDED FINANCE, HOLDS & COMMUNICATION MODELS
# =============================================================================

class Scholarship(db.Model):
    __tablename__ = "scholarships"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(255), nullable=False)
    amount = Column(Float, nullable=False)
    semester_id = Column(Integer, ForeignKey("semesters.id"), nullable=False)
    status = Column(String(20), nullable=False, default="AWARDED")  # AWARDED, DISBURSED, CANCELLED
    awarded_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    disbursed_at = Column(DateTime, nullable=True)

    student = relationship("StudentProfile", lazy="joined")
    semester = relationship("Semester", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "student_roll": self.student.roll_number if self.student else None,
            "name": self.name,
            "amount": self.amount,
            "semester_id": self.semester_id,
            "semester_code": self.semester.code if self.semester else None,
            "status": self.status,
            "awarded_at": self.awarded_at.isoformat() if self.awarded_at else None,
            "disbursed_at": self.disbursed_at.isoformat() if self.disbursed_at else None,
        }


class StudentHold(db.Model):
    __tablename__ = "student_holds"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    hold_type = Column(String(50), nullable=False)  # FINANCIAL, LIBRARY, DORMITORY, ACADEMIC
    reason = Column(Text, nullable=False)
    placed_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    placed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)

    student = relationship("StudentProfile", lazy="joined")
    officer = relationship("User", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "student_roll": self.student.roll_number if self.student else None,
            "hold_type": self.hold_type,
            "reason": self.reason,
            "placed_by": self.officer.full_name if self.officer else None,
            "placed_at": self.placed_at.isoformat() if self.placed_at else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "is_active": self.is_active,
        }


class OfficeHourSlot(db.Model):
    __tablename__ = "office_hour_slots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    lecturer_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    day_of_week = Column(String(10), nullable=False)
    start_time = Column(String(10), nullable=False)
    end_time = Column(String(10), nullable=False)
    location = Column(String(255), nullable=False)
    capacity = Column(Integer, nullable=False, default=5)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    lecturer = relationship("User", lazy="joined")
    bookings = relationship("OfficeHourBooking", back_populates="slot", cascade="all, delete-orphan", lazy="select")

    def to_dict(self):
        return {
            "id": self.id,
            "lecturer_id": self.lecturer_id,
            "lecturer_name": self.lecturer.full_name if self.lecturer else None,
            "day_of_week": self.day_of_week,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "location": self.location,
            "capacity": self.capacity,
            "booked_count": len([b for b in self.bookings if b.status == "CONFIRMED"]) if self.bookings else 0,
            "is_active": self.is_active,
        }


class OfficeHourBooking(db.Model):
    __tablename__ = "office_hour_bookings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    slot_id = Column(Integer, ForeignKey("office_hour_slots.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    booking_date = Column(Date, nullable=False)
    topic = Column(String(255), nullable=False)
    status = Column(String(20), nullable=False, default="CONFIRMED")  # CONFIRMED, CANCELLED, COMPLETED
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    slot = relationship("OfficeHourSlot", back_populates="bookings", lazy="joined")
    student = relationship("StudentProfile", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "slot_id": self.slot_id,
            "student_id": self.student_id,
            "student_roll": self.student.roll_number if self.student else None,
            "student_name": self.student.user.full_name if self.student and self.student.user else None,
            "booking_date": self.booking_date.isoformat() if self.booking_date else None,
            "topic": self.topic,
            "status": self.status,
            "slot": self.slot.to_dict() if self.slot else None,
        }


class Message(db.Model):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    sender_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    recipient_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    course_allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=True)
    subject = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    is_broadcast = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    read_at = Column(DateTime, nullable=True)

    sender = relationship("User", foreign_keys=[sender_id], lazy="joined")
    recipient = relationship("User", foreign_keys=[recipient_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "sender_id": self.sender_id,
            "sender_name": self.sender.full_name if self.sender else None,
            "recipient_id": self.recipient_id,
            "recipient_name": self.recipient.full_name if self.recipient else "Broadcast",
            "course_allocation_id": self.course_allocation_id,
            "subject": self.subject,
            "body": self.body,
            "is_broadcast": self.is_broadcast,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "read_at": self.read_at.isoformat() if self.read_at else None,
        }


class HelpdeskTicket(db.Model):
    __tablename__ = "helpdesk_tickets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category = Column(String(50), nullable=False)  # IT, ACADEMIC, FINANCE, FACILITIES, OTHER
    subject = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    priority = Column(String(20), nullable=False, default="MEDIUM")
    status = Column(String(20), nullable=False, default="OPEN")  # OPEN, IN_PROGRESS, RESOLVED, CLOSED
    assigned_to = Column(Integer, ForeignKey("users.id"), nullable=True)
    resolution_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id], lazy="joined")
    assignee = relationship("User", foreign_keys=[assigned_to], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "user_name": self.user.full_name if self.user else None,
            "category": self.category,
            "subject": self.subject,
            "message": self.message,
            "priority": self.priority,
            "status": self.status,
            "assigned_to": self.assignee.full_name if self.assignee else None,
            "resolution_notes": self.resolution_notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class CourseEvaluation(db.Model):
    __tablename__ = "course_evaluations"

    # NOTE: Strictly anonymized! NO student_id column on this table.
    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=False)
    semester_id = Column(Integer, ForeignKey("semesters.id"), nullable=False)
    rating_teaching = Column(Integer, nullable=False)
    rating_materials = Column(Integer, nullable=False)
    rating_clarity = Column(Integer, nullable=False)
    comments = Column(Text, nullable=True)
    submitted_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "allocation_id": self.allocation_id,
            "semester_id": self.semester_id,
            "rating_teaching": self.rating_teaching,
            "rating_materials": self.rating_materials,
            "rating_clarity": self.rating_clarity,
            "comments": self.comments,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
        }


class EvaluationCompletion(db.Model):
    __tablename__ = "evaluation_completions"
    __table_args__ = (UniqueConstraint("allocation_id", "student_id", name="uq_eval_completion"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id = Column(Integer, ForeignKey("course_allocations.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    completed_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class Notification(db.Model):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    notification_type = Column(String(50), nullable=False, default="SYSTEM")
    action_link = Column(String(255), nullable=True)
    is_read = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "message": self.message,
            "notification_type": self.notification_type,
            "action_link": self.action_link,
            "is_read": self.is_read,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
