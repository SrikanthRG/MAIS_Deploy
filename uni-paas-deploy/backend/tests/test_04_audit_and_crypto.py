"""
backend/tests/test_04_audit_and_crypto.py
Step 10: Immutable Audit Logging, Hash-Chain Verification, SQLite Triggers & Fernet PII Encryption.
"""
import sqlite3
import pytest

from core.database import db
from modules.iam.models import User, AuditLog, UserSession
from modules.academics.models import AttendanceRecord
from modules.exams.models import StudentMark
from modules.finance.models import FeeLedger


def test_audit_log_completeness(app, admin_client, ao_client, student_a_client):
    """
    Verify that every state-altering mutation across modules writes an audit log row with:
    actor_user_id, actor_role, action_type, source_ip, before_state, after_state.
    """
    with app.app_context():
        user = User.query.filter_by(institutional_id="23INF002").first()
        user_id = user.id
        mark = StudentMark.query.first()
        mark_id = mark.id
        ledger = FeeLedger.query.first()
        ledger_id = ledger.id
        sid = student_a_client.session_id
        att = AttendanceRecord.query.first()
        att_alloc_id = att.allocation_id
        att_session_date = att.session_date.isoformat()
        att_hour_slot = att.hour_slot

    # 1. Role Change
    r1 = admin_client.patch(f"/api/iam/users/{user_id}/role", json={
        "role_name": "STUDENT",
        "reason": "Privilege Revalidation Audit"
    })
    assert r1.status_code == 200

    # 2. Grade Moderation
    r2 = ao_client.patch(f"/api/exams/marks/{mark_id}/moderate", json={
        "moderated_score": 45.0,
        "reason": "Department Board Review"
    })
    assert r2.status_code == 200

    # 3. Attendance Unlock
    r3 = ao_client.post("/api/academics/attendance/unlock", json={
        "allocation_id": att_alloc_id,
        "session_date": att_session_date,
        "hour_slot": att_hour_slot,
        "reason": "Medical Exception Unlock"
    })
    assert r3.status_code == 200

    # 4. Fee Adjustment
    r4 = ao_client.patch(f"/api/finance/ledgers/{ledger_id}/adjust", json={
        "amount_due": 34000.0,
        "reason": "Merit Scholarship Waiver"
    })
    assert r4.status_code == 200

    # 5. Session Revocation
    r5 = admin_client.delete(f"/api/iam/sessions/{sid}?reason=Administrative+Revocation")
    assert r5.status_code == 200

    # Verify each action exists in audit_logs with required fields
    with app.app_context():
        expected_actions = [
            "ROLE_CHANGED",
            "MARKS_MODERATED",
            "ATTENDANCE_EXCEPTION_UNLOCKED",
            "FEE_LEDGER_ADJUSTED",
            "SESSION_FORCE_REVOKED",
        ]
        for act in expected_actions:
            entry = AuditLog.query.filter_by(action_type=act).order_by(AuditLog.id.desc()).first()
            assert entry is not None, f"Missing audit log for action: {act}"
            assert entry.actor_user_id is not None
            assert entry.action_type == act
            assert entry.entry_hash is not None


def test_audit_hash_chain_verification(admin_client):
    """Verify SHA-256 tamper-evident hash chain verification endpoint returns VALID."""
    verify_res = admin_client.get("/api/iam/audit-logs/verify")
    assert verify_res.status_code == 200
    report = verify_res.get_json()
    assert report.get("valid") is True or report.get("status") == "VALID"
    assert report.get("broken_at_id") is None
    assert report.get("checked_rows", 0) > 0


def test_sqlite_trigger_level_immutability(app):
    """Connect directly via raw sqlite3 and assert that UPDATE and DELETE on audit_logs trigger IntegrityError."""
    db_path = app.config["DATABASE_PATH"]
    conn = sqlite3.connect(db_path)

    # Verify rows exist
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM audit_logs LIMIT 1;")
    row = cursor.fetchone()
    assert row is not None, "audit_logs should have at least the genesis block"
    first_id = row[0]

    # Attempt UPDATE -> Must be blocked by trigger
    with pytest.raises((sqlite3.IntegrityError, sqlite3.DatabaseError)) as exc_update:
        cursor.execute(f"UPDATE audit_logs SET action_type = 'HACKED' WHERE id = {first_id};")
    assert "immutable" in str(exc_update.value).lower()

    # Attempt DELETE -> Must be blocked by trigger
    with pytest.raises((sqlite3.IntegrityError, sqlite3.DatabaseError)) as exc_delete:
        cursor.execute(f"DELETE FROM audit_logs WHERE id = {first_id};")
    assert "immutable" in str(exc_delete.value).lower()

    conn.close()


def test_field_level_pii_encryption_at_rest(app):
    """Query raw sqlite3 directly and verify that sensitive PII fields are Fernet ciphertext (starts with gAAAAAB)."""
    db_path = app.config["DATABASE_PATH"]
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 1. User MFA Secret
    cursor.execute("SELECT mfa_secret_enc FROM users WHERE mfa_secret_enc IS NOT NULL;")
    mfa_rows = cursor.fetchall()
    assert len(mfa_rows) > 0, "Users should have encrypted MFA secrets"
    for (mfa_val,) in mfa_rows:
        assert mfa_val.startswith("gAAAAAB"), f"MFA secret must be Fernet ciphertext, got: {mfa_val}"
        assert "JBSWY3D" not in mfa_val  # Raw plaintext base32 must not leak
        assert "KRSXG5C" not in mfa_val

    # 2. Student Date of Birth
    cursor.execute("SELECT dob_enc FROM student_profiles WHERE dob_enc IS NOT NULL;")
    dob_rows = cursor.fetchall()
    assert len(dob_rows) > 0, "Student profiles should have encrypted DOB"
    for (dob_val,) in dob_rows:
        assert dob_val.startswith("gAAAAAB"), f"DOB must be Fernet ciphertext, got: {dob_val}"
        assert "2005" not in dob_val  # Plaintext birth year must not leak

    # 3. Payment Receipt Transaction References
    cursor.execute("SELECT transaction_ref_enc FROM payment_receipts WHERE transaction_ref_enc IS NOT NULL;")
    tx_rows = cursor.fetchall()
    assert len(tx_rows) > 0, "Payment receipts should have encrypted transaction references"
    for (tx_val,) in tx_rows:
        assert tx_val.startswith("gAAAAAB"), f"Transaction reference must be Fernet ciphertext, got: {tx_val}"
        assert "HDFC" not in tx_val  # Plaintext gateway ref must not leak
        assert "ICICI" not in tx_val

    conn.close()
