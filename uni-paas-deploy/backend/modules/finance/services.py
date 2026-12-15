"""
backend/modules/finance/services.py
Pure business logic for Fee Ledgers, Payment Processing, and Student Requests.
"""
import uuid
from datetime import datetime
from sqlalchemy import text
from core.database import db
from core.audit import record_audit
from modules.academics.models import StudentProfile, Semester
from modules.finance.models import FeeLedger, PaymentReceipt, StudentRequest


class FinancePaymentService:
    """Manages student fee queries, atomic payment simulation, and receipt generation."""

    @staticmethod
    def process_student_payment(user_id: int, ledger_id: int, amount: float, payment_method: str) -> dict:
        """
        Processes a fee payment atomically inside a write-locked transaction (BEGIN IMMEDIATE).
        Updates ledger status, generates encrypted receipt, and logs FEE_PAYMENT_COMPLETED.
        """
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found for authenticated user.")

        # Execute inside write-locked transaction to prevent race conditions
        try:
            db.session.execute(text("BEGIN IMMEDIATE"))
        except Exception:
            # If already in a transaction, continue
            pass

        ledger = FeeLedger.query.filter_by(id=ledger_id).with_for_update().first()
        if not ledger:
            raise ValueError(f"Fee ledger with ID {ledger_id} not found.")

        if ledger.student_id != student.id:
            raise PermissionError("Fee ledger does not belong to the authenticated student.")

        if ledger.status in ("PAID", "WAIVED"):
            raise ValueError(f"Fee ledger is already {ledger.status}.")

        outstanding = round(ledger.amount_due - ledger.amount_paid, 2)
        if amount <= 0.0 or amount > outstanding + 0.001:
            raise ValueError(
                f"Invalid payment amount {amount:.2f}. Must be between 0.01 and outstanding balance ₹{outstanding:.2f}."
            )

        # Generate unique receipt number and gateway transaction reference
        receipt_no = f"RCPT-{datetime.utcnow().year}-{uuid.uuid4().hex[:8].upper()}"
        gateway_tx_ref = f"TXN-TUKE-{uuid.uuid4().hex[:12].upper()}"

        before_state = {
            "ledger_id": ledger.id,
            "amount_paid": ledger.amount_paid,
            "balance": outstanding,
            "status": ledger.status,
        }

        # Create payment receipt
        receipt = PaymentReceipt(
            receipt_number=receipt_no,
            ledger_id=ledger.id,
            student_id=student.id,
            amount=round(amount, 2),
            payment_method=payment_method,
            transaction_ref_enc=gateway_tx_ref,
            paid_at=datetime.utcnow(),
        )
        db.session.add(receipt)

        # Update ledger balance and status
        new_amount_paid = round(ledger.amount_paid + amount, 2)
        ledger.amount_paid = new_amount_paid
        if new_amount_paid >= round(ledger.amount_due, 2) - 0.001:
            ledger.status = "PAID"
            new_balance = 0.0
        else:
            ledger.status = "PARTIAL"
            new_balance = round(ledger.amount_due - new_amount_paid, 2)

        after_state = {
            "ledger_id": ledger.id,
            "amount_paid": ledger.amount_paid,
            "balance": new_balance,
            "status": ledger.status,
        }

        db.session.flush()

        # Audit log for completed fee payment
        record_audit(
            action_type="FEE_PAYMENT_COMPLETED",
            target_entity="fee_ledgers",
            target_entity_id=ledger.id,
            before_state=before_state,
            after_state=after_state,
            reason=f"Payment of ₹{amount:.2f} via {payment_method} recorded (Receipt: {receipt_no})",
        )

        db.session.commit()

        return {
            "message": "Payment processed successfully.",
            "receipt": receipt.to_dict(mask_pii=True),
            "ledger": ledger.to_dict(),
        }

    @staticmethod
    def get_student_fees_summary(user_id: int) -> dict:
        """Returns itemized fee ledgers grouped by semester and summary totals."""
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        ledgers = (
            FeeLedger.query.filter_by(student_id=student.id)
            .order_by(FeeLedger.semester_id.desc(), FeeLedger.id.asc())
            .all()
        )

        total_due = 0.0
        total_paid = 0.0
        semesters_dict = {}

        for l in ledgers:
            total_due += l.amount_due
            total_paid += l.amount_paid
            sem_code = l.semester.code if l.semester else f"Sem-{l.semester_id}"
            if sem_code not in semesters_dict:
                semesters_dict[sem_code] = {
                    "semester_id": l.semester_id,
                    "semester_code": sem_code,
                    "is_active": l.semester.is_active if l.semester else False,
                    "items": [],
                    "subtotal_due": 0.0,
                    "subtotal_paid": 0.0,
                    "subtotal_balance": 0.0,
                }
            item_dict = l.to_dict()
            semesters_dict[sem_code]["items"].append(item_dict)
            semesters_dict[sem_code]["subtotal_due"] += l.amount_due
            semesters_dict[sem_code]["subtotal_paid"] += l.amount_paid
            semesters_dict[sem_code]["subtotal_balance"] += item_dict["balance"]

        # Sort semesters so active semester is first
        sorted_semesters = sorted(
            semesters_dict.values(),
            key=lambda x: (not x["is_active"], -x["semester_id"])
        )

        total_balance = round(max(0.0, total_due - total_paid), 2)
        all_cleared = (total_balance <= 0.0 and all(l.status in ("PAID", "WAIVED") for l in ledgers))

        return {
            "summary": {
                "total_due": round(total_due, 2),
                "total_paid": round(total_paid, 2),
                "total_balance": total_balance,
                "all_cleared": all_cleared,
            },
            "semesters": sorted_semesters,
        }

    @staticmethod
    def list_student_receipts(user_id: int) -> list:
        """Lists all payment receipts belonging to the authenticated student."""
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        receipts = (
            PaymentReceipt.query.filter_by(student_id=student.id)
            .order_by(PaymentReceipt.paid_at.desc())
            .all()
        )
        return [r.to_dict(mask_pii=True) for r in receipts]

    @staticmethod
    def get_receipt_for_pdf(user_id: int, receipt_id: int):
        """Enforces student ownership ABAC; logs unauthorized access if mismatched."""
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        receipt = PaymentReceipt.query.filter_by(id=receipt_id).first()
        if not receipt:
            raise ValueError(f"Payment receipt {receipt_id} not found.")

        if receipt.student_id != student.id:
            record_audit(
                action_type="UNAUTHORIZED_SCOPE_ACCESS",
                target_entity="payment_receipts",
                target_entity_id=receipt_id,
                reason=f"User {user_id} (Student ID: {student.id}) attempted to download receipt belonging to Student ID {receipt.student_id}",
            )
            db.session.commit()
            raise PermissionError("Access denied: You are not authorized to view this payment receipt.")

        return receipt.student, receipt.ledger, receipt


class FeeGovernanceService:
    """Manages fee ledgers and adjustments for Academic Office."""

    @staticmethod
    def list_ledgers(semester_id=None, status=None, fee_category=None, roll_number=None) -> list:
        """Lists fee ledgers with optional filters."""
        query = FeeLedger.query
        if semester_id:
            query = query.filter(FeeLedger.semester_id == semester_id)
        if status:
            query = query.filter(FeeLedger.status == status)
        if fee_category:
            query = query.filter(FeeLedger.fee_category == fee_category)
        if roll_number:
            query = query.join(StudentProfile).filter(StudentProfile.roll_number == roll_number)

        ledgers = query.order_by(FeeLedger.due_date.desc(), FeeLedger.id.desc()).all()
        return [l.to_dict() for l in ledgers]

    @staticmethod
    def create_or_bulk_assign_ledgers(data, actor_user_id: int) -> dict:
        """Creates an individual ledger entry or bulk assigns to an entire program."""
        due_d = datetime.strptime(data.due_date, "%Y-%m-%d").date()

        if data.student_id:
            student = StudentProfile.query.filter_by(id=data.student_id).first()
            if not student:
                raise ValueError(f"Student with ID {data.student_id} not found.")

            ledger = FeeLedger(
                student_id=student.id,
                semester_id=data.semester_id,
                fee_category=data.fee_category,
                amount_due=data.amount_due,
                amount_paid=0.0,
                status="UNPAID",
                due_date=due_d,
            )
            db.session.add(ledger)
            db.session.flush()

            record_audit(
                action_type="FEE_LEDGER_CREATED",
                target_entity="fee_ledgers",
                target_entity_id=ledger.id,
                after_state=ledger.to_dict(),
                reason=f"Assigned {data.fee_category} fee of ₹{data.amount_due:.2f} to {student.roll_number}",
            )
            db.session.commit()
            return {"message": "Fee ledger created successfully.", "created_count": 1, "ledger": ledger.to_dict()}

        elif data.program_id:
            students = StudentProfile.query.filter_by(
                program_id=data.program_id, academic_status="ACTIVE"
            ).all()
            if not students:
                raise ValueError(f"No active students found for program ID {data.program_id}.")

            created = []
            for s in students:
                l = FeeLedger(
                    student_id=s.id,
                    semester_id=data.semester_id,
                    fee_category=data.fee_category,
                    amount_due=data.amount_due,
                    amount_paid=0.0,
                    status="UNPAID",
                    due_date=due_d,
                )
                db.session.add(l)
                created.append(l)

            db.session.flush()
            record_audit(
                action_type="FEE_LEDGER_CREATED",
                target_entity="fee_ledgers",
                reason=f"Bulk-assigned {data.fee_category} fee of ₹{data.amount_due:.2f} to {len(created)} students in program {data.program_id}",
            )
            db.session.commit()
            return {"message": f"Fee ledgers created for {len(created)} students.", "created_count": len(created)}

        raise ValueError("Must provide either student_id or program_id.")

    @staticmethod
    def adjust_ledger(ledger_id: int, amount_due: float = None, status: str = None, reason: str = "") -> dict:
        """Adjusts fee ledger amount or status with strict audit logging."""
        ledger = FeeLedger.query.filter_by(id=ledger_id).first()
        if not ledger:
            raise ValueError(f"Fee ledger {ledger_id} not found.")

        before_state = {
            "amount_due": ledger.amount_due,
            "amount_paid": ledger.amount_paid,
            "status": ledger.status,
        }

        if amount_due is not None:
            ledger.amount_due = round(amount_due, 2)
            if ledger.amount_paid >= ledger.amount_due and ledger.status != "WAIVED":
                ledger.status = "PAID"
            elif ledger.amount_paid > 0 and ledger.status != "WAIVED":
                ledger.status = "PARTIAL"
            elif ledger.status != "WAIVED":
                ledger.status = "UNPAID"

        if status is not None:
            ledger.status = status

        after_state = {
            "amount_due": ledger.amount_due,
            "amount_paid": ledger.amount_paid,
            "status": ledger.status,
        }

        record_audit(
            action_type="FEE_LEDGER_ADJUSTED",
            target_entity="fee_ledgers",
            target_entity_id=ledger.id,
            before_state=before_state,
            after_state=after_state,
            reason=reason,
        )

        db.session.commit()
        return ledger.to_dict()


class StudentRequestService:
    """Manages student service requests and approvals."""

    @staticmethod
    def determine_target_role(request_type: str) -> str:
        """Routes LEAVE requests to LECTURER and administrative requests to ACADEMIC_OFFICE."""
        if request_type == "LEAVE":
            return "LECTURER"
        return "ACADEMIC_OFFICE"

    @staticmethod
    def submit_request(user_id: int, request_type: str, details: str) -> dict:
        """Submits a new student request with automatic target role routing."""
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        target_role = StudentRequestService.determine_target_role(request_type)
        req = StudentRequest(
            student_id=student.id,
            request_type=request_type,
            target_role=target_role,
            details=details,
            status="SUBMITTED",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        db.session.add(req)
        db.session.flush()

        record_audit(
            action_type="STUDENT_REQUEST_SUBMITTED",
            target_entity="student_requests",
            target_entity_id=req.id,
            after_state=req.to_dict(),
            reason=f"Student submitted {request_type} request routed to {target_role}",
        )
        db.session.commit()
        return req.to_dict()

    @staticmethod
    def list_student_requests(user_id: int) -> list:
        """Lists all requests submitted by the authenticated student."""
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        requests = (
            StudentRequest.query.filter_by(student_id=student.id)
            .order_by(StudentRequest.created_at.desc())
            .all()
        )
        return [r.to_dict() for r in requests]

    @staticmethod
    def list_office_requests(status: str = None, request_type: str = None) -> list:
        """Lists requests routed to ACADEMIC_OFFICE."""
        query = StudentRequest.query.filter_by(target_role="ACADEMIC_OFFICE")
        if status:
            query = query.filter_by(status=status)
        if request_type:
            query = query.filter_by(request_type=request_type)

        requests = query.order_by(StudentRequest.created_at.desc()).all()
        return [r.to_dict() for r in requests]

    @staticmethod
    def review_office_request(request_id: int, status: str, reviewer_notes: str, actor_user_id: int) -> dict:
        """Updates request status and reviewer notes with audit logging."""
        req = StudentRequest.query.filter_by(id=request_id).first()
        if not req:
            raise ValueError(f"Student request {request_id} not found.")

        before_state = {
            "status": req.status,
            "reviewed_by": req.reviewed_by,
            "reviewer_notes": req.reviewer_notes,
        }

        req.status = status
        req.reviewed_by = actor_user_id
        req.reviewer_notes = reviewer_notes
        req.updated_at = datetime.utcnow()

        after_state = {
            "status": req.status,
            "reviewed_by": req.reviewed_by,
            "reviewer_notes": req.reviewer_notes,
        }

        record_audit(
            action_type="STUDENT_REQUEST_REVIEWED",
            target_entity="student_requests",
            target_entity_id=req.id,
            before_state=before_state,
            after_state=after_state,
            reason=f"Request {request_id} marked {status} by officer {actor_user_id}",
        )
        db.session.commit()
        return req.to_dict()
