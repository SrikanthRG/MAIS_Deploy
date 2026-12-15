"""
backend/tests/test_01_rbac_abac_security.py
Step 10: Security, Authentication, RBAC/ABAC Isolation & Zero-Trust Verification.
"""
from datetime import datetime, timedelta
import pyotp
import pytest

from core.database import db
from modules.iam.models import User, UserSession, AuditLog
from modules.academics.models import CourseAllocation, Course, Semester
from modules.finance.models import PaymentReceipt


def test_login_lockout_after_five_failed_attempts(app, client):
    """Verify invalid password increments failed_login_attempts, writes LOGIN_FAILED, and locks account after 5 attempts."""
    email = "martin.horvath@student.tuke.sk"

    with app.app_context():
        user = User.query.filter_by(email=email).first()
        user.failed_login_attempts = 0
        user.locked_until = None
        db.session.commit()

    # 1-4 failed attempts
    for i in range(1, 5):
        res = client.post("/api/iam/auth/login", json={"identifier": email, "password": "WrongPassword!"})
        assert res.status_code == 401
        with app.app_context():
            u = User.query.filter_by(email=email).first()
            assert u.failed_login_attempts == i
            assert u.locked_until is None

    # 5th failed attempt -> locks account
    res5 = client.post("/api/iam/auth/login", json={"identifier": email, "password": "WrongPassword!"})
    assert res5.status_code == 401
    with app.app_context():
        u = User.query.filter_by(email=email).first()
        assert u.failed_login_attempts == 5
        assert u.locked_until is not None
        assert u.locked_until > datetime.utcnow()

        # Verify audit log recorded LOGIN_FAILED
        log = AuditLog.query.filter_by(action_type="LOGIN_FAILED", target_entity_id=u.institutional_id).order_by(AuditLog.id.desc()).first()
        assert log is not None
        assert log.actor_user_id == u.id

    # 6th attempt -> rejected due to lock
    res6 = client.post("/api/iam/auth/login", json={"identifier": email, "password": "WrongPassword!"})
    assert res6.status_code == 401
    data6 = res6.get_json() or {}
    assert "locked" in data6.get("message", "").lower()


def test_mandatory_mfa_roles(app):
    """Verify ID_ADMIN and ACADEMIC_OFFICE return mfa_required: true and require valid TOTP to establish session."""
    for email, secret in [
        ("admin@tuke.sk", "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"),
        ("office@tuke.sk", "KRSXG5CTMVRXEZLUKRSXG5CTMVRXEZLU"),
    ]:
        client = app.test_client()
        login_res = client.post("/api/iam/auth/login", json={"identifier": email, "password": "Mais@2026"})
        assert login_res.status_code == 200
        data = login_res.get_json() or {}
        assert data.get("mfa_required") is True
        assert "mfa_challenge_token" in data

        # Session cookie must NOT be set prior to MFA verification
        assert client.get_cookie("mais_session") is None

        # Invalid TOTP code -> rejected
        bad_mfa = client.post("/api/iam/auth/mfa/verify", json={
            "mfa_challenge_token": data["mfa_challenge_token"],
            "totp_code": "000000",
        })
        assert bad_mfa.status_code == 401

        # Valid TOTP code -> establishes session cookie
        totp = pyotp.TOTP(secret).now()
        good_mfa = client.post("/api/iam/auth/mfa/verify", json={
            "mfa_challenge_token": data["mfa_challenge_token"],
            "totp_code": totp,
        })
        assert good_mfa.status_code == 200
        res_data = good_mfa.get_json() or {}
        assert res_data.get("session_id") is not None
        assert client.get_cookie("mais_session") is not None


def test_cannot_disable_mfa_for_mandatory_roles(admin_client, ao_client, student_a_client):
    """Verify ID_ADMIN and ACADEMIC_OFFICE cannot disable MFA (403), while optional roles can (200)."""
    adm_res = admin_client.post("/api/iam/auth/mfa/disable")
    assert adm_res.status_code == 403
    assert adm_res.get_json().get("error") == "MFA_MANDATORY_ROLE"

    ao_res = ao_client.post("/api/iam/auth/mfa/disable")
    assert ao_res.status_code == 403
    assert ao_res.get_json().get("error") == "MFA_MANDATORY_ROLE"

    stu_res = student_a_client.post("/api/iam/auth/mfa/disable")
    assert stu_res.status_code == 200
    assert stu_res.get_json().get("status") == "MFA_DISABLED"


def test_csrf_and_default_deny(student_a_client, app):
    """Verify POST without CSRF token fails (403), and unconfigured routes trigger global default-deny (403)."""
    # 1. State-changing request missing X-CSRF-Token
    csrf_fail = student_a_client.post(
        "/api/academics/student/enroll",
        include_csrf=False,
        json={"allocation_id": 1}
    )
    assert csrf_fail.status_code == 403
    assert csrf_fail.get_json().get("error") == "CSRF_VALIDATION_FAILED"

    # 2. Global Default-Deny guard on undecorated route under /api/*
    denied = student_a_client.get("/api/_test_unprotected")
    assert denied.status_code == 403
    assert denied.get_json().get("error") == "DEFAULT_DENY_ENDPOINT"


def test_cross_role_matrix_segregation(student_a_client, lecturer_a_client, admin_client):
    """Verify strict cross-role separation: students, lecturers, and ID admins are barred from unauthorized domains."""
    # Student barred from Admin, AO, and Lecturer APIs
    assert student_a_client.get("/api/iam/users").status_code == 403
    assert student_a_client.get("/api/academics/schools").status_code == 403
    assert student_a_client.post("/api/exams/results/publish", json={"semester_id": 1}).status_code == 403
    assert student_a_client.get("/api/academics/lecturer/courses").status_code == 403

    # Lecturer barred from Admin and AO APIs
    assert lecturer_a_client.get("/api/iam/sessions").status_code == 403
    assert lecturer_a_client.post("/api/exams/results/publish", json={"semester_id": 1}).status_code == 403

    # ID Admin strictly barred from modifying academic grades, attendance, and financial ledgers
    assert admin_client.post("/api/academics/lecturer/attendance/1", json={"attendance": []}).status_code == 403
    assert admin_client.patch("/api/exams/marks/1/moderate", json={"moderated_score": 45.0, "reason": "Admin test"}).status_code == 403
    assert admin_client.patch("/api/finance/ledgers/1/adjust", json={"adjustment_amount": -500.0, "reason": "Admin test"}).status_code == 403


def test_abac_resource_ownership_isolation(app, lecturer_a_client, student_a_client):
    """Verify ABAC scope isolation: lecturers cannot access unallocated courses; students cannot download peer receipts."""
    # 1. Lecturer ABAC check: Dr. Anita (FAC101) accessing Prof. Karthik's (FAC102) allocation
    with app.app_context():
        karthik = User.query.filter_by(institutional_id="FAC102").first()
        course = Course.query.first()
        sem = Semester.query.first()
        karthik_alloc = CourseAllocation.query.filter_by(lecturer_id=karthik.id).first()
        if not karthik_alloc:
            karthik_alloc = CourseAllocation(
                course_id=course.id,
                semester_id=sem.id,
                lecturer_id=karthik.id,
                section="B"
            )
            db.session.add(karthik_alloc)
            db.session.commit()
        karthik_alloc_id = karthik_alloc.id

    anita_res = lecturer_a_client.get(f"/api/academics/lecturer/courses/{karthik_alloc_id}/roster")
    assert anita_res.status_code == 403
    assert anita_res.get_json().get("error") == "UNAUTHORIZED_SCOPE_ACCESS"

    with app.app_context():
        log = AuditLog.query.filter_by(
            action_type="UNAUTHORIZED_SCOPE_ACCESS",
            target_entity="ENDPOINT"
        ).order_by(AuditLog.id.desc()).first()
        assert log is not None

    # 2. Student ABAC check: Martin downloading Elena's payment receipt PDF
    with app.app_context():
        elena = User.query.filter_by(institutional_id="23INF002").first()
        elena_receipt = PaymentReceipt.query.filter(PaymentReceipt.student.has(user_id=elena.id)).first()
        assert elena_receipt is not None
        elena_receipt_id = elena_receipt.id

    martin_snoop = student_a_client.get(f"/api/finance/student/receipts/{elena_receipt_id}/pdf")
    assert martin_snoop.status_code == 403
    assert martin_snoop.get_json().get("error") == "UNAUTHORIZED_SCOPE_ACCESS"

    with app.app_context():
        log_receipt = AuditLog.query.filter_by(
            action_type="UNAUTHORIZED_SCOPE_ACCESS",
            target_entity="payment_receipts",
            target_entity_id=elena_receipt_id
        ).order_by(AuditLog.id.desc()).first()
        assert log_receipt is not None


def test_idle_timeout_and_force_revocation(app, student_a_client, student_b_client, admin_client):
    """Verify session idle timeout (> 30m) expires session, and ID Admin force-revocation immediately revokes."""
    # 1. Idle Timeout
    sid = student_a_client.session_id
    with app.app_context():
        sess = UserSession.query.filter_by(session_id=sid).first()
        # Backdate last_activity_at by 35 minutes
        sess.last_activity_at = datetime.utcnow() - timedelta(minutes=35)
        db.session.commit()

    idle_res = student_a_client.get("/api/iam/auth/me")
    assert idle_res.status_code == 401
    assert idle_res.get_json().get("error") == "SESSION_IDLE_TIMEOUT"

    # 2. Force Revocation by ID Admin
    sid_b = student_b_client.session_id
    revoke_res = admin_client.delete(f"/api/iam/sessions/{sid_b}?reason=Security+Audit")
    assert revoke_res.status_code == 200

    b_res = student_b_client.get("/api/iam/auth/me")
    assert b_res.status_code == 401
    assert b_res.get_json().get("error") == "SESSION_REVOKED"
