"""
backend/tests/test_02_e2e_academic_flow.py
Step 10: Complete End-to-End Academic Lifecycle Acceptance Test.
Flow: Onboard -> Setup -> Attend/Marks -> Moderate/Publish -> Hall Ticket Gate -> Fee Pay -> Transcripts & Public Verification.
"""
import io
import csv
from datetime import date, datetime, timedelta
import pytest

from core.database import db
from modules.iam.models import User
from modules.academics.models import Course, CourseAllocation, StudentProfile, Semester, Enrollment
from modules.exams.models import StudentMark, AssessmentComponent, SemesterResult
from modules.finance.models import FeeLedger


def test_full_academic_lifecycle(app, admin_client, ao_client, lecturer_a_client):
    """
    Executes a single continuous acceptance flow across all 4 MAIS roles:
    1. ID Admin onboards a new student via CSV.
    2. Academic Office sets up course, allocation, timetable slots (with 409 conflict checks), and elective window.
    3. Lecturer records attendance (with lock & unlock workflow) and locks marks (enforcing 100% weight).
    4. Academic Office moderates marks and publishes semester results.
    5. Student tests fee-gated hall ticket, pays fees, views SGPA, downloads transcripts, and executes public verification.
    """
    # ── 1. ID Admin Onboarding ───────────────────────────────────────────────
    csv_buffer = io.StringIO()
    writer = csv.writer(csv_buffer)
    writer.writerow(["institutional_id", "full_name", "email", "department_code", "program_code", "batch_year", "temp_password"])
    writer.writerow(["23INF999", "Zuzana Kováčová Test", "zuzana.kovacova.test@student.tuke.sk", "KPI", "BC-INF", "2023", "Mais@2026"])
    csv_bytes = io.BytesIO(csv_buffer.getvalue().encode("utf-8"))

    onboard_res = admin_client.post(
        "/api/iam/users/bulk-onboard",
        data={"file": (csv_bytes, "students.csv", "text/csv")},
        content_type="multipart/form-data"
    )
    assert onboard_res.status_code == 200, f"Onboarding failed: {onboard_res.get_data(as_text=True)}"
    assert onboard_res.get_json().get("created", 0) >= 1

    with app.app_context():
        zuzana_user = User.query.filter_by(institutional_id="23INF999").first()
        assert zuzana_user is not None
        zuzana_profile = StudentProfile.query.filter_by(user_id=zuzana_user.id).first()
        assert zuzana_profile is not None
        zuzana_student_id = zuzana_profile.id
        zuzana_user_id = zuzana_user.id

    # ── 2. Academic Office Setup ─────────────────────────────────────────────
    # Fetch active semester
    sem_res = ao_client.get("/api/academics/semesters")
    assert sem_res.status_code == 200
    active_sem_id = sem_res.get_json()["semesters"][0]["id"]

    # Create a new elective course: "Cloud Architecture"
    course_res = ao_client.post("/api/academics/courses", json={
        "code": "23INF701",
        "title": "Cloud Architecture",
        "department_id": 1,
        "credits": 4,
        "course_type": "ELECTIVE",
        "capacity": 2,
    })
    assert course_res.status_code == 201
    course_id = course_res.get_json()["course"]["id"]

    # Allocate FAC101 (doc. Novák)
    with app.app_context():
        novak_user = User.query.filter_by(institutional_id="FAC101").first()
        novak_id = novak_user.id

    alloc_res = ao_client.post("/api/academics/allocations", json={
        "course_id": course_id,
        "semester_id": active_sem_id,
        "lecturer_id": novak_id,
        "section": "A",
    })
    assert alloc_res.status_code == 201
    alloc_id = alloc_res.get_json()["allocation"]["id"]

    # Add Timetable Slot 1: LH-201, MON 11:00-12:00
    slot1_res = ao_client.post("/api/academics/timetable/slots", json={
        "allocation_id": alloc_id,
        "room": "LH-201",
        "day_of_week": "MON",
        "slot_type": "LECTURE",
        "start_time": "11:00",
        "end_time": "12:00",
    })
    assert slot1_res.status_code == 201

    # Overlapping Room Slot -> Expect 409 TIMETABLE_CONFLICT
    with app.app_context():
        other_alloc = CourseAllocation.query.filter(CourseAllocation.id != alloc_id, CourseAllocation.semester_id == active_sem_id).first()
        other_alloc_id = other_alloc.id

    room_clash = ao_client.post("/api/academics/timetable/slots", json={
        "allocation_id": other_alloc_id,
        "room": "LH-201",
        "day_of_week": "MON",
        "slot_type": "LECTURE",
        "start_time": "11:00",
        "end_time": "12:00",
    })
    assert room_clash.status_code == 409
    assert room_clash.get_json().get("error") == "TIMETABLE_CONFLICT"

    # Open Elective Window
    open_win = ao_client.patch(f"/api/academics/semesters/{active_sem_id}/elective-window", json={
        "elective_window_open": True,
    })
    assert open_win.status_code == 200

    # Create client for Zuzana (the newly onboarded student)
    from conftest import AuthClient
    zuzana_client = AuthClient(app, "zuzana.kovacova.test@student.tuke.sk", "Mais@2026")

    # Enroll Zuzana in the course -> 201 ENROLLED
    enroll_res = zuzana_client.post("/api/academics/student/enroll", json={"allocation_id": alloc_id})
    assert enroll_res.status_code == 201

    # Prerequisite Check Test: Cloud Computing (requires Computer Networks 23INF501)
    with app.app_context():
        cloud_course = Course.query.filter_by(code="23INF503").first()
        cloud_alloc = CourseAllocation.query.filter_by(course_id=cloud_course.id).first()
        cloud_alloc_id = cloud_alloc.id

    prereq_fail = zuzana_client.post("/api/academics/student/enroll", json={"allocation_id": cloud_alloc_id})
    assert prereq_fail.status_code == 422
    assert prereq_fail.get_json().get("error") == "PREREQUISITE_NOT_MET"

    # ── 3. Lecturer Attendance & Assessment Workflow ─────────────────────────
    today_str = date.today().isoformat()
    att_res = lecturer_a_client.post(f"/api/academics/lecturer/attendance/{alloc_id}", json={
        "session_date": today_str,
        "hour_slot": 1,
        "records": [{"student_id": zuzana_student_id, "status": "PRESENT"}]
    })
    assert att_res.status_code == 200

    # Backdate session date by 48h to trigger edit window expiration (423 ATTENDANCE_LOCKED)
    old_date = (date.today() - timedelta(days=2)).isoformat()
    with app.app_context():
        from modules.academics.models import AttendanceRecord
        old_rec = AttendanceRecord(
            allocation_id=alloc_id,
            student_id=zuzana_student_id,
            session_date=date.today() - timedelta(days=2),
            hour_slot=2,
            status="ABSENT",
            marked_by=novak_id,
            marked_at=datetime.utcnow() - timedelta(hours=48),
        )
        db.session.add(old_rec)
        db.session.commit()

    locked_att = lecturer_a_client.post(f"/api/academics/lecturer/attendance/{alloc_id}", json={
        "session_date": old_date,
        "hour_slot": 2,
        "records": [{"student_id": zuzana_student_id, "status": "PRESENT"}]
    })
    assert locked_att.status_code == 423
    assert locked_att.get_json().get("error") == "ATTENDANCE_LOCKED"

    # Academic Office unlocks attendance
    unlock_att = ao_client.post("/api/academics/attendance/unlock", json={
        "allocation_id": alloc_id,
        "session_date": old_date,
        "hour_slot": 2,
        "reason": "Administrative Exception for Medical Leave",
    })
    assert unlock_att.status_code == 200

    # Now lecturer can re-edit locked attendance session
    re_edit_att = lecturer_a_client.post(f"/api/academics/lecturer/attendance/{alloc_id}", json={
        "session_date": old_date,
        "hour_slot": 2,
        "records": [{"student_id": zuzana_student_id, "status": "PRESENT"}]
    })
    assert re_edit_att.status_code == 200

    # Setup assessment component schema summing to 100%
    comp_res = lecturer_a_client.post(f"/api/exams/lecturer/allocations/{alloc_id}/components", json={
        "title": "Comprehensive Theory & Practice",
        "component_type": "INTERNAL",
        "max_score": 100.0,
        "weight_percent": 100.0,
    })
    assert comp_res.status_code in (200, 201)
    comp_data = comp_res.get_json()
    comp_id = (comp_data.get("component") or comp_data["components"][0])["id"]

    # Enter draft marks for Zuzana
    draft_res = lecturer_a_client.post(f"/api/exams/lecturer/allocations/{alloc_id}/marks/draft", json={
        "component_id": comp_id,
        "entries": [{"student_id": zuzana_student_id, "score": 88.0, "is_absent": False}]
    })
    assert draft_res.status_code == 200

    # Lock allocation marks
    lock_res = lecturer_a_client.post(f"/api/exams/lecturer/allocations/{alloc_id}/marks/lock")
    assert lock_res.status_code == 200

    # Verify lecturer cannot modify locked marks
    post_lock = lecturer_a_client.post(f"/api/exams/lecturer/allocations/{alloc_id}/marks/draft", json={
        "component_id": comp_id,
        "entries": [{"student_id": zuzana_student_id, "score": 95.0, "is_absent": False}]
    })
    assert post_lock.status_code == 423
    assert post_lock.get_json().get("error") == "MARKS_LOCKED"

    # ── 4. Academic Office Moderation & Result Publication ───────────────────
    with app.app_context():
        mark = StudentMark.query.filter_by(student_id=zuzana_student_id, component_id=comp_id).first()
        assert mark is not None
        mark_id = mark.id

    mod_res = ao_client.patch(f"/api/exams/marks/{mark_id}/moderate", json={
        "moderated_score": 90.0,
        "reason": "Department Moderation Board Review",
    })
    assert mod_res.status_code == 200

    # Publish Semester Results (computes SGPA/CGPA)
    pub_res = ao_client.post("/api/exams/results/publish", json={"semester_id": active_sem_id})
    assert pub_res.status_code == 200

    # Verify official sealed transcript PDF download
    ao_pdf = ao_client.get(f"/api/exams/ao/transcripts/{zuzana_student_id}/pdf")
    assert ao_pdf.status_code == 200
    assert ao_pdf.data.startswith(b"%PDF")

    # Verify regulatory CSV export
    csv_report = ao_client.get(f"/api/exams/reports/export?report_type=pass_percentage&semester_id={active_sem_id}")
    assert csv_report.status_code == 200
    assert "text/csv" in csv_report.headers.get("Content-Type", "")

    # ── 5. Student Hall Ticket, Fee Payment & External Verification ──────────
    # Assign an unpaid exam fee ledger
    with app.app_context():
        active_db_sem = Semester.query.filter_by(is_active=True).first()
        sem_for_fee = active_db_sem.id if active_db_sem else active_sem_id
        exam_fee = FeeLedger(
            student_id=zuzana_student_id,
            semester_id=sem_for_fee,
            fee_category="EXAM",
            amount_due=2500.0,
            amount_paid=0.0,
            due_date=date.today(),
            status="UNPAID",
        )
        db.session.add(exam_fee)
        db.session.commit()
        exam_fee_id = exam_fee.id

    # Hall ticket should be BLOCKED due to unpaid exam fee
    ht_blocked = zuzana_client.get("/api/exams/student/hall-ticket")
    assert ht_blocked.status_code == 403
    assert ht_blocked.get_json().get("error") == "HALL_TICKET_BLOCKED"

    # Student pays fee online
    pay_res = zuzana_client.post("/api/finance/student/pay", json={
        "ledger_id": exam_fee_id,
        "amount": 2500.0,
        "payment_method": "UPI",
    })
    assert pay_res.status_code == 201
    receipt_data = pay_res.get_json()["receipt"]
    receipt_id = receipt_data["id"]

    # Verify downloadable PDF payment receipt
    rcpt_pdf = zuzana_client.get(f"/api/finance/student/receipts/{receipt_id}/pdf")
    assert rcpt_pdf.status_code == 200
    assert rcpt_pdf.data.startswith(b"%PDF")

    # Hall ticket is now UNBLOCKED (200 PDF)
    ht_ok = zuzana_client.get("/api/exams/student/hall-ticket")
    assert ht_ok.status_code == 200
    assert ht_ok.data.startswith(b"%PDF")

    # Verify student sees published SGPA/CGPA and downloads unofficial transcript
    results_res = zuzana_client.get("/api/exams/student/results")
    assert results_res.status_code == 200
    unofficial_pdf = zuzana_client.get("/api/exams/student/transcript/pdf")
    assert unofficial_pdf.status_code == 200
    assert unofficial_pdf.data.startswith(b"%PDF")

    # External Direct Verification
    from conftest import AuthClient
    client_raw = app.test_client()

    pub_verify_req = client_raw.post("/api/exams/public/verify", json={
        "student_institutional_id": "23INF999",
        "requester_name": "Google HR",
        "requester_organization": "Google LLC",
        "requester_email": "recruiting@google.com",
        "purpose": "EMPLOYMENT",
    })
    assert pub_verify_req.status_code == 201
    v_data = pub_verify_req.get_json()["verification"]
    v_id = v_data["id"]
    v_code = v_data["verification_code"]

    # Academic Office approves verification request
    approve_res = ao_client.patch(f"/api/exams/ao/verifications/{v_id}", json={
        "action": "APPROVE"
    })
    assert approve_res.status_code == 200

    # Public confirmation
    pub_lookup = client_raw.get(f"/api/exams/public/verify/{v_code}")
    assert pub_lookup.status_code == 200
    lookup_data = pub_lookup.get_json()["verification"]
    assert lookup_data["status"] == "VERIFIED"
    assert "password_hash" not in str(lookup_data)
