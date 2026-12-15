"""
backend/tests/test_06_extended_university_features.py
Comprehensive End-to-End Test Suite for University-Grade MAIS Extensions:
1. Course catalog, curriculum progression, and degree audit.
2. Waitlist lifecycle (join, position query, leave/promote).
3. RFC 5545 iCalendar (.ics) timetable exports.
4. Rotating QR code attendance token generation & student check-in.
5. Teaching Assistant delegation subpermissions & strict final-grade isolation.
6. Formal grade appeal lifecycle (student submit -> AO resolve).
7. Student administrative holds blocking enrollment & transcript generation.
8. Course evaluations with strict anonymity (zero student_id in evaluation store).
9. ID Admin support impersonation session lifecycle & audit log trail.
"""
import pytest
from sqlalchemy import select, text
from core.database import db
from modules.academics.models import StudentProfile, CourseAllocation, Room
from modules.finance.models import StudentHold, CourseEvaluation, EvaluationCompletion
from modules.iam.models import User, AuditLog


def test_01_course_catalog_and_curriculum(student_a_client, ao_client):
    """Test 1: Course corequisites, curriculum versions & degree audit."""
    # 1. Course catalog
    res = student_a_client.get("/api/academics/catalog")
    assert res.status_code == 200
    catalog = res.get_json()["courses"]
    assert len(catalog) > 0
    prog_course = next((c for c in catalog if c["code"] == "23INF501"), None)
    assert prog_course is not None
    assert prog_course["credits"] in (4, 6, 20)

    # 2. Curriculum version
    curr_res = student_a_client.get("/api/academics/curriculum/BC-INF")
    assert curr_res.status_code == 200
    curr_data = curr_res.get_json()["curriculum"]
    assert curr_data["program_code"] == "BC-INF"
    assert curr_data["total_credits_required"] in (180, 200)

    # 3. Student degree audit
    audit_res = student_a_client.get("/api/academics/student/degree-audit")
    assert audit_res.status_code == 200
    audit_data = audit_res.get_json()["audit"]
    assert "total_required_credits" in audit_data
    assert "progress_percentage" in audit_data


def test_02_waitlist_lifecycle(student_a_client, app):
    """Test 2: Waitlist join, position query, and cancellation."""
    with app.app_context():
        from modules.academics.models import Enrollment, CourseAllocation
        enrolled_ids = [e.allocation_id for e in Enrollment.query.filter_by(student_id=1, status="ENROLLED").all()]
        alloc = CourseAllocation.query.filter(~CourseAllocation.id.in_(enrolled_ids)).first()
        if not alloc:
            alloc = CourseAllocation(course_id=1, semester_id=1, lecturer_id=3, section="B")
            db.session.add(alloc)
            db.session.commit()
        target_alloc_id = alloc.id

    join_res = student_a_client.post("/api/academics/student/waitlist/join", json={"allocation_id": target_alloc_id})
    assert join_res.status_code == 201
    join_data = join_res.get_json()
    assert join_data["status"] == "WAITING"
    waitlist_id = join_data["waitlist_id"]
    assert join_data["position"] >= 1

    # Check student waitlist entries
    list_res = student_a_client.get("/api/academics/student/waitlist")
    assert list_res.status_code == 200
    entries = list_res.get_json()["waitlists"]
    assert any(e["id"] == waitlist_id for e in entries)

    # Leave waitlist
    leave_res = student_a_client.post("/api/academics/student/waitlist/leave", json={"waitlist_id": waitlist_id})
    assert leave_res.status_code == 200
    assert leave_res.get_json()["status"] == "DROPPED"


def test_03_rfc5545_icalendar_export(student_a_client, lecturer_a_client):
    """Test 3: RFC 5545 iCalendar (.ics) export validity."""
    # Student timetable export
    s_res = student_a_client.get("/api/academics/student/timetable/export.ics")
    assert s_res.status_code == 200
    assert "text/calendar" in s_res.headers.get("Content-Type", "")
    ics_text = s_res.get_data(as_text=True)
    assert "BEGIN:VCALENDAR" in ics_text
    assert "VERSION:2.0" in ics_text
    assert "END:VCALENDAR" in ics_text

    # Lecturer timetable export
    l_res = lecturer_a_client.get("/api/academics/lecturer/timetable/export.ics")
    assert l_res.status_code == 200
    assert "text/calendar" in l_res.headers.get("Content-Type", "")
    l_text = l_res.get_data(as_text=True)
    assert "BEGIN:VCALENDAR" in l_text
    assert "END:VCALENDAR" in l_text


def test_04_rotating_qr_attendance(lecturer_a_client, student_a_client, student_b_client):
    """Test 4: Rotating 2-minute QR attendance token generation and student check-in."""
    # Lecturer generates token
    gen_res = lecturer_a_client.post("/api/academics/attendance/qr/generate", json={
        "allocation_id": 1,
        "session_date": "2026-11-23"
    })
    assert gen_res.status_code == 200
    qr_data = gen_res.get_json()
    token = qr_data["token"]
    assert token is not None
    assert qr_data["expires_in_seconds"] == 120

    # Student Martin checks in
    checkin_res = student_a_client.post("/api/academics/attendance/qr/checkin", json={"token": token})
    assert checkin_res.status_code == 200
    assert checkin_res.get_json()["status"] == "RECORDED"

    # Martin attempts duplicate check-in with same token -> rejected
    dup_res = student_a_client.post("/api/academics/attendance/qr/checkin", json={"token": token})
    assert dup_res.status_code == 400
    assert "already checked in" in dup_res.get_json()["message"].lower()


def test_05_ta_delegation_and_grade_lock_isolation(lecturer_a_client, student_a_client):
    """Test 5: TA delegation assignment & strict 403 on publishing final grades."""
    # Lecturer assigns TA delegation to user 4 (Martin) for labs
    ta_res = lecturer_a_client.post("/api/academics/allocations/1/delegations", json={
        "ta_user_id": 4,
        "permissions": ["MARK_ATTENDANCE", "GRADE_LABS"]
    })
    assert ta_res.status_code == 201
    assert ta_res.get_json()["ta_user_id"] == 4

    # TA list delegations
    list_res = lecturer_a_client.get("/api/academics/allocations/1/delegations")
    assert list_res.status_code == 200
    assert len(list_res.get_json()["delegations"]) >= 1

    # TA / Student Martin must be strictly forbidden (403) from publishing final results
    pub_res = student_a_client.post("/api/exams/ao/results/publish", json={"semester_id": 1})
    assert pub_res.status_code == 403


def test_06_formal_grade_appeal_lifecycle(student_a_client, ao_client):
    """Test 6: Formal grade appeal submission and Academic Office resolution."""
    # Student Martin submits grade appeal for allocation 1
    submit_res = student_a_client.post("/api/exams/appeals", json={
        "allocation_id": 1,
        "reason": "Discrepancy in continuous assessment score calculation."
    })
    assert submit_res.status_code == 201
    appeal_id = submit_res.get_json()["id"]

    # AO lists appeals
    ao_list = ao_client.get("/api/exams/appeals")
    assert ao_list.status_code == 200
    appeals = ao_list.get_json()["appeals"]
    assert any(a["id"] == appeal_id for a in appeals)

    # AO resolves appeal
    resolve_res = ao_client.patch(f"/api/exams/appeals/{appeal_id}", json={
        "status": "APPROVED",
        "resolution_notes": "Recalculation verified. 5 bonus points awarded."
    })
    assert resolve_res.status_code == 200
    assert resolve_res.get_json()["status"] == "APPROVED"


def test_07_student_hold_blocks_enrollment_and_transcripts(student_b_client, ao_client, app):
    """Test 7: Student administrative hold blocks enrollment and transcript PDF release."""
    # Elena has an active library hold seeded in section 20
    # 1. Enrollment blocked
    enroll_res = student_b_client.post("/api/academics/student/enroll", json={"allocation_id": 1})
    assert enroll_res.status_code == 403
    assert enroll_res.get_json().get("error") == "ENROLLMENT_BLOCKED_BY_HOLD"

    # 2. Unofficial transcript download blocked
    trans_res = student_b_client.get("/api/exams/student/transcript")
    assert trans_res.status_code == 403
    assert trans_res.get_json().get("error") == "TRANSCRIPT_BLOCKED_BY_HOLD"

    # 3. Official transcript release blocked for AO as well
    with app.app_context():
        elena_profile = StudentProfile.query.filter_by(roll_number="23INF002").first()
        elena_id = elena_profile.id
    ao_trans_res = ao_client.get(f"/api/exams/ao/transcripts/{elena_id}/pdf")
    assert ao_trans_res.status_code == 403
    assert ao_trans_res.get_json().get("error") == "TRANSCRIPT_BLOCKED_BY_HOLD"

    # 4. AO resolves Elena's hold
    holds_res = ao_client.get(f"/api/finance/holds?student_id={elena_id}&active_only=true")
    assert holds_res.status_code == 200
    holds = holds_res.get_json()["holds"]
    assert len(holds) > 0
    hold_id = holds[0]["id"]

    res_hold = ao_client.post(f"/api/finance/holds/{hold_id}/resolve")
    assert res_hold.status_code == 200
    assert res_hold.get_json()["status"] == "RESOLVED"

    # 5. Elena can now proceed past the hold gate (no longer blocked by hold)
    post_hold_res = student_b_client.post("/api/academics/student/enroll", json={"allocation_id": 1})
    assert post_hold_res.get_json().get("error") != "ENROLLMENT_BLOCKED_BY_HOLD"


def test_08_anonymous_course_evaluation(student_a_client, lecturer_a_client, app):
    """Test 8: Course evaluation strictly anonymized + completion tracking."""
    # Martin submits evaluation for allocation 1
    eval_res = student_a_client.post("/api/finance/evaluations", json={
        "allocation_id": 1,
        "rating_teaching": 5,
        "rating_materials": 4,
        "rating_fairness": 5,
        "comments": "Excellent lectures and practical laboratory assignments."
    })
    assert eval_res.status_code == 201
    assert eval_res.get_json()["status"] == "SUCCESS"

    # Verify Database Anonymity: Zero student_id stored in course_evaluations
    with app.app_context():
        with db.engine.connect() as conn:
            columns = [col["name"] for col in conn.execute(text("PRAGMA table_info(course_evaluations)")).mappings()]
            assert "student_id" not in columns, "CRITICAL PRIVACY VIOLATION: student_id must NOT exist in course_evaluations"

    # Attempt duplicate evaluation -> blocked
    dup_eval = student_a_client.post("/api/finance/evaluations", json={
        "allocation_id": 1,
        "rating_teaching": 4,
        "rating_materials": 4,
        "rating_fairness": 4
    })
    assert dup_eval.status_code == 400

    # Student completion status
    comp_res = student_a_client.get("/api/finance/evaluations/completed")
    assert comp_res.status_code == 200
    assert 1 in comp_res.get_json()["completed_allocation_ids"]

    # Lecturer views summary
    summary_res = lecturer_a_client.get("/api/finance/allocations/1/evaluations")
    assert summary_res.status_code == 200
    sum_data = summary_res.get_json()["summary"]
    assert sum_data["submission_count"] >= 1
    assert sum_data["avg_teaching"] > 0


def test_09_id_admin_impersonation_session_and_audit(admin_client, student_a_client, app):
    """Test 9: ID Admin support impersonation session lifecycle & audit log trail."""
    with app.app_context():
        martin = User.query.filter_by(institutional_id="23INF001").first()
        martin_id = martin.id
        admin_u = User.query.filter_by(institutional_id="ADM001").first()
        admin_id = admin_u.id

    # ID Admin starts impersonation of Martin
    start_res = admin_client.post("/api/iam/impersonate/start", json={
        "target_user_id": martin_id,
        "reason": "Troubleshooting student fee ledger synchronization."
    })
    assert start_res.status_code == 200
    data = start_res.get_json()
    token = data["session_token"]
    assert token is not None
    assert data["target_user"]["username"] == "23inf001"

    # ID Admin cannot impersonate another admin
    admin_target_res = admin_client.post("/api/iam/impersonate/start", json={
        "target_user_id": admin_id,
        "reason": "Invalid administrative impersonation attempt."
    })
    assert admin_target_res.status_code == 403

    # Check status
    status_res = admin_client.get(f"/api/iam/impersonate/status?session_token={token}")
    assert status_res.status_code == 200
    assert status_res.get_json()["active"] is True

    # Stop impersonation
    stop_res = admin_client.post("/api/iam/impersonate/stop", json={"session_token": token})
    assert stop_res.status_code == 200
    assert stop_res.get_json()["status"] == "SUCCESS"

    # Verify audit log trail in DB
    with app.app_context():
        start_log = AuditLog.query.filter_by(action_type="USER_IMPERSONATION_STARTED").first()
        assert start_log is not None
        assert start_log.actor_user_id == admin_id

        end_log = AuditLog.query.filter_by(action_type="USER_IMPERSONATION_ENDED").first()
        assert end_log is not None