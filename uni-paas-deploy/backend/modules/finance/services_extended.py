"""
Extended services for Finance & Cross-Cutting Features:
- ScholarshipService
- StudentHoldService
- OfficeHourService
- MessagingHelpdeskService
- EvaluationService (strictly anonymized course evaluations)
"""
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any

from sqlalchemy import select, func, and_
from core.database import db
from core.audit import record_audit
from modules.finance.models import (
    Scholarship,
    StudentHold,
    OfficeHourSlot,
    OfficeHourBooking,
    Message,
    HelpdeskTicket,
    CourseEvaluation,
    EvaluationCompletion,
    Notification
)
from modules.academics.models import StudentProfile, LecturerProfile, CourseAllocation, Course


class ScholarshipService:
    @staticmethod
    def get_student_scholarships(student_id: int) -> List[Dict[str, Any]]:
        stmt = select(Scholarship).where(Scholarship.student_id == student_id).order_by(Scholarship.created_at.desc())
        results = db.session.execute(stmt).scalars().all()
        return [
            {
                "id": s.id,
                "student_id": s.student_id,
                "scholarship_type": s.scholarship_type,
                "amount": float(s.amount),
                "currency": s.currency,
                "semester": s.semester,
                "status": s.status,
                "disbursed_at": s.disbursed_at.isoformat() if s.disbursed_at else None,
                "notes": s.notes,
                "created_at": s.created_at.isoformat() if s.created_at else None
            }
            for s in results
        ]

    @staticmethod
    def list_all_scholarships(semester: Optional[str] = None) -> List[Dict[str, Any]]:
        stmt = select(Scholarship, StudentProfile).join(StudentProfile, Scholarship.student_id == StudentProfile.id)
        if semester:
            stmt = stmt.where(Scholarship.semester == semester)
        stmt = stmt.order_by(Scholarship.created_at.desc())
        rows = db.session.execute(stmt).all()
        return [
            {
                "id": s.id,
                "student_id": s.student_id,
                "student_reg_no": st.roll_number,
                "scholarship_type": s.scholarship_type,
                "amount": float(s.amount),
                "currency": s.currency,
                "semester": s.semester,
                "status": s.status,
                "disbursed_at": s.disbursed_at.isoformat() if s.disbursed_at else None,
                "notes": s.notes,
                "created_at": s.created_at.isoformat() if s.created_at else None
            }
            for s, st in rows
        ]

    @staticmethod
    def award_scholarship(
        student_id: int,
        scholarship_type: str,
        amount: float,
        currency: str,
        semester: str,
        awarded_by: int,
        notes: Optional[str] = None
    ) -> Dict[str, Any]:
        student = db.session.get(StudentProfile, student_id)
        if not student:
            raise ValueError("Student not found")

        scholarship = Scholarship(
            student_id=student_id,
            scholarship_type=scholarship_type,
            amount=amount,
            currency=currency,
            semester=semester,
            status="DISBURSED",
            disbursed_at=datetime.now(timezone.utc),
            notes=notes
        )
        db.session.add(scholarship)
        db.session.flush()

        notif = Notification(
            user_id=student.user_id,
            title="Scholarship Awarded",
            message=f"You have been awarded a {scholarship_type} scholarship of {amount} {currency} for semester {semester}.",
            notification_type="FINANCE",
            is_read=False
        )
        db.session.add(notif)

        record_audit(
            action_type="SCHOLARSHIP_AWARDED",
            target_entity="SCHOLARSHIP",
            target_entity_id=scholarship.id,
            after_state={"student_id": student_id, "amount": amount, "type": scholarship_type, "semester": semester},
            actor_user_id=awarded_by
        )
        db.session.commit()
        return {"id": scholarship.id, "status": "DISBURSED", "amount": amount}


class StudentHoldService:
    @staticmethod
    def has_active_hold(student_id: int, hold_type: Optional[str] = None) -> tuple[bool, List[Dict[str, Any]]]:
        stmt = select(StudentHold).where(
            and_(
                StudentHold.student_id == student_id,
                StudentHold.resolved_at.is_(None)
            )
        )
        if hold_type:
            stmt = stmt.where(StudentHold.hold_type == hold_type)
        holds = db.session.execute(stmt).scalars().all()
        holds_data = [
            {
                "id": h.id,
                "hold_type": h.hold_type,
                "reason": h.reason,
                "placed_at": h.placed_at.isoformat() if h.placed_at else None
            }
            for h in holds
        ]
        return len(holds) > 0, holds_data

    @staticmethod
    def list_holds(student_id: Optional[int] = None, active_only: bool = True) -> List[Dict[str, Any]]:
        stmt = select(StudentHold, StudentProfile).join(StudentProfile, StudentHold.student_id == StudentProfile.id)
        if student_id:
            stmt = stmt.where(StudentHold.student_id == student_id)
        if active_only:
            stmt = stmt.where(StudentHold.resolved_at.is_(None))
        stmt = stmt.order_by(StudentHold.placed_at.desc())
        rows = db.session.execute(stmt).all()
        return [
            {
                "id": h.id,
                "student_id": h.student_id,
                "student_reg_no": st.roll_number,
                "hold_type": h.hold_type,
                "reason": h.reason,
                "placed_by": h.placed_by,
                "placed_at": h.placed_at.isoformat() if h.placed_at else None,
                "resolved_at": h.resolved_at.isoformat() if h.resolved_at else None,
                                "is_active": h.resolved_at is None
            }
            for h, st in rows
        ]

    @staticmethod
    def place_hold(student_id: int, hold_type: str, reason: str, placed_by: int) -> Dict[str, Any]:
        student = db.session.get(StudentProfile, student_id)
        if not student:
            raise ValueError("Student not found")

        hold = StudentHold(
            student_id=student_id,
            hold_type=hold_type,
            reason=reason,
            placed_by=placed_by,
            placed_at=datetime.now(timezone.utc)
        )
        db.session.add(hold)
        db.session.flush()

        notif = Notification(
            user_id=student.user_id,
            title="Administrative Hold Placed",
            message=f"An administrative hold ({hold_type}) has been placed on your account: {reason}",
            notification_type="SYSTEM",
            is_read=False
        )
        db.session.add(notif)

        record_audit(
            action_type="STUDENT_HOLD_PLACED",
            target_entity="STUDENT_HOLD",
            target_entity_id=hold.id,
            after_state={"student_id": student_id, "hold_type": hold_type, "reason": reason},
            actor_user_id=placed_by
        )
        db.session.commit()
        return {"id": hold.id, "status": "ACTIVE"}

    @staticmethod
    def resolve_hold(hold_id: int, resolved_by: int) -> Dict[str, Any]:
        hold = db.session.get(StudentHold, hold_id)
        if not hold:
            raise ValueError("Hold not found")
        if hold.resolved_at is not None:
            raise ValueError("Hold already resolved")

        hold.resolved_at = datetime.now(timezone.utc)
        hold.is_active = False

        student = db.session.get(StudentProfile, hold.student_id)
        if student:
            notif = Notification(
                user_id=student.user_id,
                title="Administrative Hold Resolved",
                message=f"The administrative hold ({hold.hold_type}) on your account has been resolved.",
                notification_type="SYSTEM",
                is_read=False
            )
            db.session.add(notif)

        record_audit(
            action_type="STUDENT_HOLD_RESOLVED",
            target_entity="STUDENT_HOLD",
            target_entity_id=hold.id,
            after_state={"student_id": hold.student_id, "hold_type": hold.hold_type},
            actor_user_id=resolved_by
        )
        db.session.commit()
        return {"id": hold.id, "status": "RESOLVED"}


class OfficeHourService:
    @staticmethod
    def create_slot(
        lecturer_id: int,
        day_of_week: str,
        start_time: str,
        end_time: str,
        location: str,
        max_students: int = 5
    ) -> Dict[str, Any]:
        slot = OfficeHourSlot(
            lecturer_id=lecturer_id,
            day_of_week=day_of_week,
            start_time=start_time,
            end_time=end_time,
            location=location,
            max_students=max_students,
            is_active=True
        )
        db.session.add(slot)
        db.session.commit()
        return {"id": slot.id, "day": day_of_week, "time": f"{start_time} - {end_time}"}

    @staticmethod
    def list_lecturer_slots(lecturer_id: int) -> List[Dict[str, Any]]:
        stmt = select(OfficeHourSlot).where(OfficeHourSlot.lecturer_id == lecturer_id).order_by(OfficeHourSlot.day_of_week)
        slots = db.session.execute(stmt).scalars().all()
        res = []
        for s in slots:
            b_stmt = select(func.count(OfficeHourBooking.id)).where(
                and_(
                    OfficeHourBooking.slot_id == s.id,
                    OfficeHourBooking.status == "BOOKED"
                )
            )
            booked_count = db.session.execute(b_stmt).scalar() or 0
            res.append({
                "id": s.id,
                "day_of_week": s.day_of_week,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "location": s.location,
                "max_students": s.max_students,
                "is_active": s.is_active,
                "booked_count": booked_count
            })
        return res

    @staticmethod
    def list_all_available_slots() -> List[Dict[str, Any]]:
        stmt = select(OfficeHourSlot, LecturerProfile).join(LecturerProfile, OfficeHourSlot.lecturer_id == LecturerProfile.id).where(
            OfficeHourSlot.is_active.is_(True)
        )
        rows = db.session.execute(stmt).all()
        res = []
        for s, l in rows:
            b_stmt = select(func.count(OfficeHourBooking.id)).where(
                and_(
                    OfficeHourBooking.slot_id == s.id,
                    OfficeHourBooking.status == "BOOKED"
                )
            )
            booked_count = db.session.execute(b_stmt).scalar() or 0
            res.append({
                "id": s.id,
                "lecturer_id": l.id,
                "lecturer_name": f"{l.title or ''} {l.staff_id}".strip(),
                "day_of_week": s.day_of_week,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "location": s.location,
                "max_students": s.max_students,
                "booked_count": booked_count,
                "is_available": booked_count < s.max_students
            })
        return res

    @staticmethod
    def book_slot(slot_id: int, student_id: int, topic: str) -> Dict[str, Any]:
        slot = db.session.get(OfficeHourSlot, slot_id)
        if not slot or not slot.is_active:
            raise ValueError("Office hour slot not found or inactive")

        b_stmt = select(func.count(OfficeHourBooking.id)).where(
            and_(
                OfficeHourBooking.slot_id == slot_id,
                OfficeHourBooking.status == "BOOKED"
            )
        )
        booked_count = db.session.execute(b_stmt).scalar() or 0
        if booked_count >= slot.max_students:
            raise ValueError("Slot is at maximum capacity")

        dup_stmt = select(OfficeHourBooking).where(
            and_(
                OfficeHourBooking.slot_id == slot_id,
                OfficeHourBooking.student_id == student_id,
                OfficeHourBooking.status == "BOOKED"
            )
        )
        if db.session.execute(dup_stmt).scalars().first():
            raise ValueError("Student has already booked this slot")

        booking = OfficeHourBooking(
            slot_id=slot_id,
            student_id=student_id,
            booking_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            topic=topic,
            status="BOOKED"
        )
        db.session.add(booking)
        db.session.commit()
        return {"id": booking.id, "status": "BOOKED"}

    @staticmethod
    def list_student_bookings(student_id: int) -> List[Dict[str, Any]]:
        stmt = select(OfficeHourBooking, OfficeHourSlot, LecturerProfile).join(
            OfficeHourSlot, OfficeHourBooking.slot_id == OfficeHourSlot.id
        ).join(
            LecturerProfile, OfficeHourSlot.lecturer_id == LecturerProfile.id
        ).where(
            OfficeHourBooking.student_id == student_id
        ).order_by(OfficeHourBooking.created_at.desc())
        rows = db.session.execute(stmt).all()
        return [
            {
                "id": b.id,
                "slot_id": s.id,
                "lecturer_name": f"{l.title or ''} {l.staff_id}".strip(),
                "day_of_week": s.day_of_week,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "location": s.location,
                "booking_date": b.booking_date,
                "topic": b.topic,
                "status": b.status
            }
            for b, s, l in rows
        ]


class MessagingHelpdeskService:
    @staticmethod
    def send_message(
        sender_id: int,
        recipient_id: int,
        subject: str,
        body: str,
        parent_id: Optional[int] = None
    ) -> Dict[str, Any]:
        msg = Message(
            sender_id=sender_id,
            recipient_id=recipient_id,
            subject=subject,
            body=body,
            parent_id=parent_id,
            is_read=False
        )
        db.session.add(msg)
        db.session.flush()

        notif = Notification(
            user_id=recipient_id,
            title=f"New Message: {subject[:30]}",
            message=f"You received a message: {body[:60]}...",
            notification_type="SYSTEM",
            is_read=False
        )
        db.session.add(notif)
        db.session.commit()
        return {"id": msg.id, "sent_at": msg.sent_at.isoformat()}

    @staticmethod
    def list_user_messages(user_id: int, folder: str = "inbox") -> List[Dict[str, Any]]:
        if folder == "sent":
            stmt = select(Message).where(Message.sender_id == user_id).order_by(Message.sent_at.desc())
        else:
            stmt = select(Message).where(Message.recipient_id == user_id).order_by(Message.sent_at.desc())
        messages = db.session.execute(stmt).scalars().all()
        return [
            {
                "id": m.id,
                "sender_id": m.sender_id,
                "recipient_id": m.recipient_id,
                "subject": m.subject,
                "body": m.body,
                "is_read": m.is_read,
                "sent_at": m.sent_at.isoformat() if m.sent_at else None
            }
            for m in messages
        ]

    @staticmethod
    def mark_message_read(message_id: int, user_id: int) -> bool:
        msg = db.session.get(Message, message_id)
        if not msg or msg.recipient_id != user_id:
            return False
        msg.is_read = True
        db.session.commit()
        return True

    @staticmethod
    def create_helpdesk_ticket(
        student_id: int,
        category: str,
        subject: str,
        description: str
    ) -> Dict[str, Any]:
        ticket = HelpdeskTicket(
            student_id=student_id,
            category=category,
            subject=subject,
            description=description,
            status="OPEN"
        )
        db.session.add(ticket)
        db.session.commit()
        return {"id": ticket.id, "status": "OPEN"}

    @staticmethod
    def list_helpdesk_tickets(student_id: Optional[int] = None) -> List[Dict[str, Any]]:
        stmt = select(HelpdeskTicket, StudentProfile).join(StudentProfile, HelpdeskTicket.student_id == StudentProfile.id)
        if student_id:
            stmt = stmt.where(HelpdeskTicket.student_id == student_id)
        stmt = stmt.order_by(HelpdeskTicket.created_at.desc())
        rows = db.session.execute(stmt).all()
        return [
            {
                "id": t.id,
                "student_id": t.student_id,
                "student_reg_no": st.roll_number,
                "category": t.category,
                "subject": t.subject,
                "description": t.description,
                "status": t.status,
                "resolution_notes": t.resolution_notes,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None
            }
            for t, st in rows
        ]

    @staticmethod
    def resolve_helpdesk_ticket(ticket_id: int, status: str, resolution_notes: str, resolved_by: int) -> Dict[str, Any]:
        ticket = db.session.get(HelpdeskTicket, ticket_id)
        if not ticket:
            raise ValueError("Ticket not found")
        ticket.status = status
        ticket.resolution_notes = resolution_notes
        ticket.resolved_at = datetime.now(timezone.utc)
        ticket.assigned_to = resolved_by

        student = db.session.get(StudentProfile, ticket.student_id)
        if student:
            notif = Notification(
                user_id=student.user_id,
                title=f"Helpdesk Ticket {ticket.status}",
                message=f"Your ticket '{ticket.subject}' status has been updated: {resolution_notes}",
                notification_type="SYSTEM",
                is_read=False
            )
            db.session.add(notif)

        record_audit(
            action_type="HELPDESK_TICKET_RESOLVED",
            target_entity="HELPDESK_TICKET",
            target_entity_id=ticket.id,
            after_state={"status": status, "student_id": ticket.student_id},
            actor_user_id=resolved_by
        )
        db.session.commit()
        return {"id": ticket.id, "status": ticket.status}


class EvaluationService:
    @staticmethod
    def submit_evaluation(
        allocation_id: int,
        student_id: int,
        rating_teaching: int,
        rating_materials: int,
        rating_fairness: int,
        comments: Optional[str] = None
    ) -> Dict[str, Any]:
        alloc = db.session.get(CourseAllocation, allocation_id)
        if not alloc:
            raise ValueError("Course allocation not found")

        comp_stmt = select(EvaluationCompletion).where(
            and_(
                EvaluationCompletion.allocation_id == allocation_id,
                EvaluationCompletion.student_id == student_id
            )
        )
        if db.session.execute(comp_stmt).scalars().first():
            raise ValueError("You have already submitted an evaluation for this course.")

        completion = EvaluationCompletion(
            allocation_id=allocation_id,
            student_id=student_id,
            completed_at=datetime.now(timezone.utc)
        )
        db.session.add(completion)

        evaluation = CourseEvaluation(
            allocation_id=allocation_id,
            semester_id=alloc.semester_id,
            rating_teaching=rating_teaching,
            rating_materials=rating_materials,
            rating_clarity=rating_fairness,
            comments=comments
        )
        db.session.add(evaluation)
        db.session.commit()
        return {"status": "SUCCESS", "message": "Evaluation submitted anonymously"}

    @staticmethod
    def get_completed_allocations_for_student(student_id: int) -> List[int]:
        stmt = select(EvaluationCompletion.allocation_id).where(EvaluationCompletion.student_id == student_id)
        return list(db.session.execute(stmt).scalars().all())

    @staticmethod
    def get_course_evaluation_summary(allocation_id: int) -> Dict[str, Any]:
        stmt = select(
            func.count(CourseEvaluation.id),
            func.avg(CourseEvaluation.rating_teaching),
            func.avg(CourseEvaluation.rating_materials),
            func.avg(CourseEvaluation.rating_clarity)
        ).where(CourseEvaluation.allocation_id == allocation_id)
        count, avg_teach, avg_mat, avg_fair = db.session.execute(stmt).one()

        c_stmt = select(CourseEvaluation.comments).where(
            and_(
                CourseEvaluation.allocation_id == allocation_id,
                CourseEvaluation.comments.isnot(None),
                CourseEvaluation.comments != ""
            )
        )
        comments = list(db.session.execute(c_stmt).scalars().all())

        return {
            "allocation_id": allocation_id,
            "submission_count": count or 0,
            "avg_teaching": round(float(avg_teach), 2) if avg_teach else 0.0,
            "avg_materials": round(float(avg_mat), 2) if avg_mat else 0.0,
            "avg_fairness": round(float(avg_fair), 2) if avg_fair else 0.0,
            "comments": comments
        }