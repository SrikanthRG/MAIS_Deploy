"""
backend/tests/test_10_defense_in_depth.py
Regression & verification suite for CIA Triad resolution and defense-in-depth controls:
  1. Full 15-column UserProfile Fernet ciphertext-at-rest verification (raw sqlite3)
  2. Removal of legacy backend/agent/ and 404 verification on /api/agent/* & /api/chat/navigate
  3. Concurrent active session cap (MAX_ACTIVE_SESSIONS_PER_USER=3) + AI Bot memory purge + audit
  4. Session fixation revocation & mid-session User-Agent/IP anomaly audit logging
  5. CSV formula-injection neutralization (=, +, -, @) on IAM & Exams CSV exports
  6. Strict Content-Type: application/json enforcement (415 UNSUPPORTED_MEDIA_TYPE)
  7. Path containment guard (resolve_safe_download_path) blocking traversal
  8. Strict production secret validator (validate_startup_secrets) & is_cookie_secure()
"""
import os
import sqlite3
import pytest

from core.database import db
from core.audit import record_audit
from core.security import (
    resolve_safe_download_path,
    sanitize_csv_cell,
    sanitize_csv_rows,
    is_cookie_secure,
    unsign_session_id,
)
from config import validate_startup_secrets
from modules.iam.models import User, UserProfile, UserSession, AuditLog
from modules.ai_bot import session_store


def test_user_profile_all_15_pii_columns_encrypted_at_rest(app):
    """Verify every UserProfile PII column stores Fernet gAAAAAB ciphertext in raw SQLite."""
    pii_columns = [
        "chip_card_number",
        "student_number",
        "study_number",
        "birth_date",
        "place_of_birth",
        "personal_id_number",
        "id_card_number",
        "passport_number",
        "citizenship",
        "marital_status",
        "health_status",
        "permanent_address",
        "correspondence_address",
        "phone",
        "email",
    ]
    db_path = app.config["DATABASE_PATH"]
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(f"SELECT {', '.join(pii_columns)} FROM user_profiles LIMIT 10").fetchall()
    conn.close()

    assert len(rows) > 0, "Expected seeded user_profiles rows"
    for row in rows:
        for col in pii_columns:
            val = row[col]
            if val is not None:
                assert str(val).startswith("gAAAAAB"), f"Plaintext leak in user_profiles.{col}: {val!r}"

    # Verify ORM transparently decrypts for legitimate profile reads
    with app.app_context():
        prof = UserProfile.query.first()
        assert prof is not None
        assert prof.citizenship is not None and not prof.citizenship.startswith("gAAAAAB")
        assert prof.email is not None and "@" in prof.email


def test_legacy_agent_routes_completely_removed(client, student_a_client):
    """Verify legacy /api/agent/* and /api/chat/navigate routes are absent and return 404."""
    rules = [r.rule for r in student_a_client.app.url_map.iter_rules()]
    assert not any(rule.startswith("/api/agent") for rule in rules), f"Legacy agent rule still present: {rules}"
    assert "/api/chat/navigate" not in rules

    for path in ("/api/agent/execute", "/api/agent/confirm", "/api/chat/navigate"):
        res_anon = client.post(path, json={"prompt": "test"})
        assert res_anon.status_code == 404
        res_auth = student_a_client.post(path, json={"prompt": "test"})
        assert res_auth.status_code == 404


def test_concurrent_session_cap_and_ai_memory_purge(app):
    """Verify 4th concurrent login for the same user revokes the oldest session and purges AI memory."""
    clients = []
    session_ids = []
    for i in range(4):
        c = app.test_client()
        res = c.post("/api/iam/auth/login", json={
            "identifier": "martin.horvath@student.tuke.sk",
            "password": "Mais@2026",
        })
        assert res.status_code == 200
        sid = res.get_json()["session_id"]
        # Simulate in-memory AI Bot session history attached to this session
        session_store.add_turn(sid, f"Hello from session {i}", f"Ack {i}")
        assert len(session_store.get_history(sid)) == 2
        clients.append(c)
        session_ids.append(sid)

    oldest_sid = session_ids[0]
    newest_sids = session_ids[1:]

    # Oldest session must have had its AI Bot RAM purged immediately
    assert session_store.get_history(oldest_sid) == []

    # Oldest session must be revoked in DB + audit log recorded; newest 3 stay active
    with app.app_context():
        oldest = UserSession.query.filter_by(session_id=oldest_sid).first()
        assert oldest is not None and oldest.is_revoked is True

        for sid in newest_sids:
            active = UserSession.query.filter_by(session_id=sid).first()
            assert active is not None and active.is_revoked is False

        cap_audit = AuditLog.query.filter_by(
            action_type="SESSION_CONCURRENT_CAP_REVOKED",
            target_entity_id=oldest_sid,
        ).first()
        assert cap_audit is not None

    # Oldest cookie must now fail auth with 401
    denied = clients[0].get("/api/iam/auth/me")
    assert denied.status_code == 401
    assert denied.get_json().get("error") == "SESSION_REVOKED"


def test_session_fixation_and_context_anomaly_audit(app):
    """Verify login rotates/revokes prior cookie session and mid-session UA change writes anomaly audit."""
    client = app.test_client()
    res1 = client.post(
        "/api/iam/auth/login",
        json={"identifier": "martin.horvath@student.tuke.sk", "password": "Mais@2026"},
        headers={"User-Agent": "TestBrowser/1.0"},
    )
    assert res1.status_code == 200
    sid1 = res1.get_json()["session_id"]

    # Mid-session User-Agent change triggers SESSION_CONTEXT_ANOMALY audit
    me_res = client.get("/api/iam/auth/me", headers={"User-Agent": "SpoofedBrowser/9.9"})
    assert me_res.status_code == 200

    with app.app_context():
        anomaly = AuditLog.query.filter_by(
            action_type="SESSION_CONTEXT_ANOMALY",
            target_entity_id=sid1,
        ).first()
        assert anomaly is not None

    # Re-authenticating with prior cookie revokes sid1 (session fixation defense)
    res2 = client.post(
        "/api/iam/auth/login",
        json={"identifier": "martin.horvath@student.tuke.sk", "password": "Mais@2026"},
        headers={"User-Agent": "TestBrowser/1.0"},
    )
    assert res2.status_code == 200
    sid2 = res2.get_json()["session_id"]
    assert sid2 != sid1

    with app.app_context():
        s1 = UserSession.query.filter_by(session_id=sid1).first()
        s2 = UserSession.query.filter_by(session_id=sid2).first()
        assert s1.is_revoked is True
        assert s2.is_revoked is False


def test_csv_formula_injection_neutralization(app, admin_client):
    """Verify CSV exports neutralize spreadsheet formula payloads (=, +, -, @)."""
    assert sanitize_csv_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_csv_cell("+SUM(1,2)") == "'+SUM(1,2)"
    assert sanitize_csv_cell("-2+3") == "'-2+3"
    assert sanitize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert sanitize_csv_cell("normal_text") == "normal_text"
    assert sanitize_csv_cell(42) == 42

    with app.app_context():
        record_audit(
            action_type="CSV_TEST_ENTRY",
            target_entity="TEST",
            target_entity_id="1",
            reason="=HYPERLINK(\"http://evil.example\",\"click\")",
        )
        db.session.commit()

    res = admin_client.get("/api/iam/audit-logs/export?action_type=CSV_TEST_ENTRY")
    assert res.status_code == 200
    csv_body = res.get_data(as_text=True)
    assert "'=HYPERLINK" in csv_body


def test_strict_content_type_enforced_415(student_a_client):
    """Verify JSON mutation endpoints reject non-JSON payloads with 415 UNSUPPORTED_MEDIA_TYPE."""
    res = student_a_client.post(
        "/api/academics/student/enroll",
        data="allocation_id=1",
        content_type="application/x-www-form-urlencoded",
    )
    assert res.status_code == 415
    assert res.get_json().get("error") == "UNSUPPORTED_MEDIA_TYPE"


def test_path_traversal_containment_and_secret_hygiene(app):
    """Verify canonical path containment blocks traversal and strict secret validator enforces rotation."""
    base_dir = os.path.abspath(os.path.join(os.path.dirname(app.config["DATABASE_PATH"]), "syllabi"))
    os.makedirs(base_dir, exist_ok=True)

    safe = resolve_safe_download_path(base_dir, "CS101_syllabus.pdf")
    assert safe.startswith(os.path.realpath(base_dir))

    with pytest.raises(PermissionError):
        resolve_safe_download_path(base_dir, "../../etc/passwd")

    with pytest.raises(PermissionError):
        resolve_safe_download_path(base_dir, "/etc/passwd")

    # STRICT_PRODUCTION_SECRETS=True must reject placeholder keys
    with pytest.raises(RuntimeError):
        validate_startup_secrets(
            secret_key="dev-change-me-in-production-32-bytes-min",
            raw_pii_key="",
            flask_env="production",
            strict_production_secrets=True,
        )

    # STRICT_PRODUCTION_SECRETS=False permits evaluation sandbox boot
    validate_startup_secrets(
        secret_key="dev-change-me-in-production-32-bytes-min",
        raw_pii_key="",
        flask_env="production",
        strict_production_secrets=False,
    )

    with app.app_context():
        app.config["COOKIE_SECURE"] = True
        assert is_cookie_secure() is True
        app.config["COOKIE_SECURE"] = False
        assert is_cookie_secure() is False
