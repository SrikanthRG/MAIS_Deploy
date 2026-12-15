"""
backend/modules/finance/routes.py
Flask Blueprint for Module 4: Finance & Requests.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Student Fee Overview, Payment Simulation, Masked Receipts, PDF Download
• Student Document/Service Requests (Bonafide, Revaluation, Duplicate ID, Leave)
• Academic Office Fee Ledger Management, Bulk Assignment, Ledger Adjustments
• Academic Office Document Request Processing & Fulfillment
"""
from io import BytesIO
import logging
from flask import Blueprint, request, jsonify, g, send_file
from pydantic import ValidationError

from core.limiter import limiter
from core.security import require_auth, public_endpoint, validate_request_session
from modules.finance.schemas import (
    PaymentInitiateSchema,
    FeeLedgerCreateSchema,
    FeeLedgerAdjustSchema,
    StudentRequestCreateSchema,
    StudentRequestReviewSchema,
)
from modules.finance.services import (
    FinancePaymentService,
    FeeGovernanceService,
    StudentRequestService,
)
from modules.finance.pdf_generator import generate_receipt_pdf

logger = logging.getLogger("finance.routes")
blueprint = Blueprint("finance", __name__)


# ── Explicit ID Admin Barred Guard ──────────────────────────────────────────
@blueprint.before_request
def bar_id_admin_from_mutations():
    """Explicitly bars ID_ADMIN from modifying fee ledgers, processing payments, or altering financial records."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        validate_request_session()
        if hasattr(g, "current_role") and g.current_role == "ID_ADMIN":
            if any(k in request.path for k in ["/fees", "/payments", "/ledger", "/ao/fees", "/scholarships"]):
                return jsonify(
                    error="UNAUTHORIZED_ROLE_ACCESS",
                    message="ID Admins are barred from modifying fee ledgers, processing payments, or altering financial records."
                ), 403


# ── Status ───────────────────────────────────────────────────────────────────
@blueprint.get("/status")
@public_endpoint
def finance_status():
    return jsonify(module="finance", status="ONLINE", message="Finance service online.")


# ─────────────────────────────────────────────────────────────────────────────
# 1. Student Endpoints — Tab 4: Fees & Requests
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.get("/student/fees")
@require_auth(roles=["STUDENT"])
def get_student_fees():
    """Returns the authenticated student's itemized fee ledgers and summary totals."""
    try:
        data = FinancePaymentService.get_student_fees_summary(g.current_user.id)
        return jsonify(data), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404
    except Exception as exc:
        logger.error("[finance] Failed to fetch student fees: %s", exc)
        return jsonify(error="INTERNAL_ERROR", message="Failed to fetch fee details."), 500


@blueprint.post("/student/pay")
@require_auth(roles=["STUDENT"])
@limiter.limit("5 per minute")
def pay_student_fee():
    """Processes online fee payment simulation atomically inside a write-locked transaction."""
    payload = request.get_json(silent=True) or {}
    try:
        data = PaymentInitiateSchema(**payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 400

    try:
        result = FinancePaymentService.process_student_payment(
            user_id=g.current_user.id,
            ledger_id=data.ledger_id,
            amount=data.amount,
            payment_method=data.payment_method,
        )
        return jsonify(result), 201
    except PermissionError as exc:
        return jsonify(error="FORBIDDEN", message=str(exc)), 403
    except ValueError as exc:
        msg = str(exc)
        status_code = 404 if "not found" in msg.lower() else 400
        return jsonify(error="PAYMENT_ERROR", message=msg), status_code
    except Exception as exc:
        logger.error("[finance] Payment failed: %s", exc)
        return jsonify(error="INTERNAL_ERROR", message="An error occurred while processing payment."), 500


@blueprint.get("/student/receipts")
@require_auth(roles=["STUDENT"])
def list_student_receipts():
    """Lists all payment receipts belonging to the authenticated student."""
    try:
        receipts = FinancePaymentService.list_student_receipts(g.current_user.id)
        return jsonify(receipts=receipts), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404
    except Exception as exc:
        logger.error("[finance] Failed to fetch receipts: %s", exc)
        return jsonify(error="INTERNAL_ERROR", message="Failed to fetch receipts."), 500


@blueprint.get("/student/receipts/<int:receipt_id>/pdf")
@require_auth(roles=["STUDENT"])
def download_receipt_pdf(receipt_id: int):
    """Enforces ABAC ownership and streams generated official electronic receipt PDF."""
    try:
        student, ledger, receipt = FinancePaymentService.get_receipt_for_pdf(
            user_id=g.current_user.id,
            receipt_id=receipt_id,
        )
        pdf_bytes = generate_receipt_pdf(student, ledger, receipt)
        return send_file(
            BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"receipt_{receipt.receipt_number}.pdf",
        )
    except PermissionError as exc:
        return jsonify(error="UNAUTHORIZED_SCOPE_ACCESS", message=str(exc)), 403
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404
    except Exception as exc:
        logger.error("[finance] Failed to generate receipt PDF: %s", exc)
        return jsonify(error="INTERNAL_ERROR", message="Failed to generate receipt PDF."), 500


@blueprint.get("/student/requests")
@require_auth(roles=["STUDENT"])
def list_student_requests():
    """Lists submitted requests for the authenticated student."""
    try:
        requests = StudentRequestService.list_student_requests(g.current_user.id)
        return jsonify(requests=requests), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404
    except Exception as exc:
        logger.error("[finance] Failed to fetch student requests: %s", exc)
        return jsonify(error="INTERNAL_ERROR", message="Failed to fetch requests."), 500


@blueprint.post("/student/requests")
@require_auth(roles=["STUDENT"])
def submit_student_request():
    """Submits a new student request with automatic routing."""
    payload = request.get_json(silent=True) or {}
    try:
        data = StudentRequestCreateSchema(**payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 400

    try:
        req = StudentRequestService.submit_request(
            user_id=g.current_user.id,
            request_type=data.request_type,
            details=data.details,
        )
        return jsonify(message="Request submitted successfully.", request=req), 201
    except ValueError as exc:
        return jsonify(error="BAD_REQUEST", message=str(exc)), 400
    except Exception as exc:
        logger.error("[finance] Failed to submit request: %s", exc)
        return jsonify(error="INTERNAL_ERROR", message="Failed to submit request."), 500


# ─────────────────────────────────────────────────────────────────────────────
# 2. Academic Office Endpoints — Fee Governance & Document Requests
# ─────────────────────────────────────────────────────────────────────────────

@blueprint.get("/ledgers")
@require_auth(roles=["ACADEMIC_OFFICE"])
def list_fee_ledgers():
    """Lists fee ledgers filterable by semester, status, category, and roll number."""
    semester_id = request.args.get("semester_id", type=int)
    status = request.args.get("status")
    fee_category = request.args.get("fee_category")
    roll_number = request.args.get("roll_number")

    try:
        ledgers = FeeGovernanceService.list_ledgers(
            semester_id=semester_id,
            status=status,
            fee_category=fee_category,
            roll_number=roll_number,
        )
        return jsonify(ledgers=ledgers), 200
    except Exception as exc:
        logger.error("[finance] Failed to list ledgers: %s", exc)
        return jsonify(error="INTERNAL_ERROR", message="Failed to list ledgers."), 500


@blueprint.post("/ledgers")
@require_auth(roles=["ACADEMIC_OFFICE"])
def create_or_bulk_assign_ledgers():
    """Creates a new fee ledger item for a student or bulk-assigns to an entire program."""
    payload = request.get_json(silent=True) or {}
    try:
        data = FeeLedgerCreateSchema(**payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 400

    try:
        result = FeeGovernanceService.create_or_bulk_assign_ledgers(
            data=data,
            actor_user_id=g.current_user.id,
        )
        return jsonify(result), 201
    except ValueError as exc:
        return jsonify(error="BAD_REQUEST", message=str(exc)), 400
    except Exception as exc:
        logger.error("[finance] Failed to create fee ledgers: %s", exc)
        return jsonify(error="INTERNAL_ERROR", message="Failed to create fee ledgers."), 500


@blueprint.patch("/ledgers/<int:ledger_id>/adjust")
@require_auth(roles=["ACADEMIC_OFFICE"])
def adjust_fee_ledger(ledger_id: int):
    """Adjusts fee ledger amount or status with strict reason audit trail."""
    payload = request.get_json(silent=True) or {}
    try:
        data = FeeLedgerAdjustSchema(**payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 400

    try:
        updated = FeeGovernanceService.adjust_ledger(
            ledger_id=ledger_id,
            amount_due=data.amount_due,
            status=data.status,
            reason=data.reason,
        )
        return jsonify(message="Fee ledger adjusted successfully.", ledger=updated), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404
    except Exception as exc:
        logger.error("[finance] Failed to adjust fee ledger: %s", exc)
        return jsonify(error="INTERNAL_ERROR", message="Failed to adjust fee ledger."), 500


@blueprint.get("/requests")
@require_auth(roles=["ACADEMIC_OFFICE"])
def list_office_requests():
    """Lists student requests routed to Academic Office."""
    status = request.args.get("status")
    request_type = request.args.get("request_type")

    try:
        requests = StudentRequestService.list_office_requests(status=status, request_type=request_type)
        return jsonify(requests=requests), 200
    except Exception as exc:
        logger.error("[finance] Failed to list requests: %s", exc)
        return jsonify(error="INTERNAL_ERROR", message="Failed to list requests."), 500


@blueprint.patch("/requests/<int:request_id>")
@require_auth(roles=["ACADEMIC_OFFICE"])
def review_office_request(request_id: int):
    """Reviews and updates student request status."""
    payload = request.get_json(silent=True) or {}
    try:
        data = StudentRequestReviewSchema(**payload)
    except ValidationError as err:
        return jsonify(error="VALIDATION_ERROR", details=err.errors()), 400

    try:
        req = StudentRequestService.review_office_request(
            request_id=request_id,
            status=data.status,
            reviewer_notes=data.reviewer_notes,
            actor_user_id=g.current_user.id,
        )
        return jsonify(message="Request reviewed successfully.", request=req), 200
    except ValueError as exc:
        return jsonify(error="NOT_FOUND", message=str(exc)), 404
    except Exception as exc:
        logger.error("[finance] Failed to review request: %s", exc)
        return jsonify(error="INTERNAL_ERROR", message="Failed to review request."), 500

from modules.finance.routes_extended import register_extended_finance_routes
register_extended_finance_routes(blueprint)
