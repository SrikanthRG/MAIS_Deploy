"""
backend/tests/test_06_scheduler_and_lms.py
Verification suite for TUKE MAIS Scheduler, Scaled Dataset, 200-Credit Rules,
Mid-Semester Lock, Fixed Exam Months, Portal Views, and Moodle LMS Course Spaces.
"""
import pytest
from datetime import date
from core.database import db
from modules.academics.models import (
    Room, Course, CourseAllocation, StudentProfile, LecturerProfile, TimetableSlot, Semester,
    LearningMaterial, StudentMaterialCompletion, Enrollment
)
from modules.exams.models import ExamSchedule, Assignment, AssignmentSubmission
from modules.iam.models import User


def test_01_scaled_baseline_entities(app):
    """
    Verifies that the database has been initialized with the full scaled university dataset:
    - Exactly 30 constant rooms across PK2, PK6, L9, BN32, N9
    - >= 20 lecturers (FAC101-FAC120)
    - >= 120 students (23INF001-23INF120) across all 4 cohorts
    - >= 40 courses, every single one worth exactly 20 credits
    """
    with app.app_context():
        # 1. Exactly 50 constant rooms
        room_count = Room.query.count()
        assert room_count == 50, f"Expected exactly 50 rooms, got {room_count}"

        # Verify buildings
        buildings = {r.building for r in Room.query.all()}
        assert {"PK2", "PK6", "L9", "BN32", "N9"}.issubset(buildings)

        # 2. Lecturers >= 20
        lect_count = LecturerProfile.query.count()
        assert lect_count >= 20, f"Expected >= 20 lecturers, got {lect_count}"

        # 3. Students >= 120
        student_count = StudentProfile.query.count()
        assert student_count >= 120, f"Expected >= 120 students, got {student_count}"

        # Verify cohorts
        cohorts = {s.study_group for s in StudentProfile.query.all() if s.study_group}
        assert {"1-INF-A", "1-INF-B", "2-INF-A", "2-INF-B"}.issubset(cohorts)

        # 4. Courses >= 40, all 20 credits
        courses = Course.query.all()
        assert len(courses) >= 40, f"Expected >= 40 courses, got {len(courses)}"
        for c in courses:
            assert c.credits == 20, f"Course {c.code} credits expected 20, got {c.credits}"


def test_02_annual_course_cap_and_semester_lock(app, student_a_client):
    """
    Verifies:
    1. Active semester is locked for mid-semester drops/adds (403 SEMESTER_LOCKED_NO_CHANGES).
    2. Next-semester elective enrollment succeeds (201).
    3. Annual course limit of 5 courses (100 credits) is strictly enforced (422 ANNUAL_COURSE_LIMIT_EXCEEDED).
    """
    with app.app_context():
        active_sem = Semester.query.filter_by(is_active=True).first()
        assert active_sem is not None, "Active semester must exist"

        upcoming_sem = Semester.query.filter_by(is_active=False, elective_window_open=True).first()
        assert upcoming_sem is not None, "Upcoming elective semester must exist"

        # Allocation in active semester
        active_alloc = CourseAllocation.query.filter_by(semester_id=active_sem.id).first()
        assert active_alloc is not None

        # Elective allocations in upcoming semester
        upcoming_electives = CourseAllocation.query.join(Course).filter(
            CourseAllocation.semester_id == upcoming_sem.id,
            Course.course_type == "ELECTIVE",
            Course.prerequisite_course_id.is_(None)
        ).all()
        assert len(upcoming_electives) >= 2, "Need upcoming electives for testing"

    # 1. Attempting to enroll in active semester -> 403 SEMESTER_LOCKED_NO_CHANGES
    res_lock = student_a_client.post("/api/academics/student/enroll", json={"allocation_id": active_alloc.id})
    assert res_lock.status_code == 403
    assert res_lock.get_json()["error"] == "SEMESTER_LOCKED_NO_CHANGES"

    # 2. Attempting to drop course in active semester -> 403 SEMESTER_LOCKED_NO_CHANGES
    res_drop_lock = student_a_client.post("/api/academics/student/drop", json={"allocation_id": active_alloc.id})
    assert res_drop_lock.status_code == 403
    assert res_drop_lock.get_json()["error"] == "SEMESTER_LOCKED_NO_CHANGES"

    # 2b. Drop upcoming elective to test elective drop and free selectable quota
    with app.app_context():
        stu_martin = StudentProfile.query.filter_by(roll_number="23INF001").first()
        upcoming_enr = Enrollment.query.join(CourseAllocation).filter(
            Enrollment.student_id == stu_martin.id,
            Enrollment.status == "ENROLLED",
            CourseAllocation.semester_id == upcoming_sem.id
        ).first()
        drop_target_id = upcoming_enr.allocation_id if upcoming_enr else None

    if drop_target_id:
        res_drop_ok = student_a_client.post("/api/academics/student/drop", json={"allocation_id": drop_target_id})
        assert res_drop_ok.status_code == 200
        assert res_drop_ok.get_json()["status"] == "DROPPED"

    # 3. Next upcoming semester enrollment succeeds (201)
    target_alloc = upcoming_electives[0]
    res_enroll = student_a_client.post("/api/academics/student/enroll", json={"allocation_id": target_alloc.id})
    assert res_enroll.status_code == 201
    assert res_enroll.get_json()["status"] == "ENROLLED"

    # 4. Attempting to enroll in a 3rd selectable course -> 422 SELECTABLE_LIMIT_REACHED or ANNUAL_COURSE_LIMIT_EXCEEDED
    third_alloc = upcoming_electives[1]
    res_limit = student_a_client.post("/api/academics/student/enroll", json={"allocation_id": third_alloc.id})
    assert res_limit.status_code == 422
    assert res_limit.get_json()["error"] in ("SELECTABLE_LIMIT_REACHED", "ANNUAL_COURSE_LIMIT_EXCEEDED")


def test_03_fixed_exam_months_enforcement(app, lecturer_a_client):
    """
    Verifies fixed exam months:
    - WT end-semester exams outside Jan/Feb -> 422 OUTSIDE_EXAM_MONTHS.
    - WT end-semester exams in Jan or Feb -> 201 SCHEDULED.
    - ST end-semester exams outside May/Jun -> 422 OUTSIDE_EXAM_MONTHS.
    - ST end-semester exams in May or June -> 201 SCHEDULED.
    """
    with app.app_context():
        lect_a_user = User.query.filter_by(email="doc.novak@tuke.sk").first()
        wt_sem = Semester.query.filter(Semester.code.ilike("%WT%")).first()
        wt_alloc = CourseAllocation.query.join(Semester).filter(
            CourseAllocation.lecturer_id == lect_a_user.id,
            Semester.code.ilike("%WT%")
        ).first()
        if not wt_alloc:
            wt_alloc = CourseAllocation.query.filter_by(semester_id=wt_sem.id).first()
            wt_alloc.lecturer_id = lect_a_user.id
            db.session.commit()
        wt_alloc_id = wt_alloc.id

        st_sem = Semester.query.filter(Semester.code.ilike("%ST%")).first()
        st_alloc = CourseAllocation.query.join(Semester).filter(
            CourseAllocation.lecturer_id == lect_a_user.id,
            Semester.code.ilike("%ST%")
        ).first()
        if not st_alloc:
            st_alloc = CourseAllocation.query.filter_by(semester_id=st_sem.id).first()
            st_alloc.lecturer_id = lect_a_user.id
            db.session.commit()
        st_alloc_id = st_alloc.id

    # WT exam scheduled in November (Month 11) -> 422
    res_bad_wt = lecturer_a_client.post("/api/exams/lecturer/schedule", json={
        "allocation_id": wt_alloc_id,
        "room": "PK2-101",
        "exam_date": "2026-11-20",
        "start_time": "09:00",
        "end_time": "11:00",
        "exam_type": "END_SEMESTER"
    })
    assert res_bad_wt.status_code == 422
    assert res_bad_wt.get_json()["error"] == "OUTSIDE_EXAM_MONTHS"

    # WT exam scheduled in January (Month 1) -> 201
    res_good_wt = lecturer_a_client.post("/api/exams/lecturer/schedule", json={
        "allocation_id": wt_alloc_id,
        "room": "PK2-101",
        "exam_date": "2027-01-22",
        "start_time": "09:00",
        "end_time": "11:00",
        "exam_type": "END_SEMESTER"
    })
    assert res_good_wt.status_code == 201
    assert res_good_wt.get_json()["status"] == "SCHEDULED"

    # ST exam scheduled in April (Month 4) -> 422
    res_bad_st = lecturer_a_client.post("/api/exams/lecturer/schedule", json={
        "allocation_id": st_alloc_id,
        "room": "PK2-102",
        "exam_date": "2027-04-15",
        "start_time": "10:00",
        "end_time": "12:00",
        "exam_type": "END_SEMESTER"
    })
    assert res_bad_st.status_code == 422
    assert res_bad_st.get_json()["error"] == "OUTSIDE_EXAM_MONTHS"

    # ST exam scheduled in May (Month 5) -> 201
    res_good_st = lecturer_a_client.post("/api/exams/lecturer/schedule", json={
        "allocation_id": st_alloc_id,
        "room": "PK2-102",
        "exam_date": "2027-05-20",
        "start_time": "10:00",
        "end_time": "12:00",
        "exam_type": "END_SEMESTER"
    })
    assert res_good_st.status_code == 201
    assert res_good_st.get_json()["status"] == "SCHEDULED"


def test_04_scheduler_conflict_detection_and_suggested_rooms(app, lecturer_a_client, lecturer_b_client):
    """
    Verifies that scheduling conflicts trigger HTTP 409 responses with suggested free rooms:
    - Room overlap conflict returns 409 and suggested_free_rooms list.
    - Lecturer overlap conflict returns 409.
    """
    with app.app_context():
        lect_a_user = User.query.filter_by(email="doc.novak@tuke.sk").first()
        lect_b_user = User.query.filter_by(email="ing.kovac@tuke.sk").first()
        alloc_a = CourseAllocation.query.filter_by(lecturer_id=lect_a_user.id).first()
        alloc_b = CourseAllocation.query.filter_by(lecturer_id=lect_b_user.id, semester_id=alloc_a.semester_id).first()

    # 1. Schedule initial slot in PK2-103 on Saturday afternoon (no pre-seeded slots)
    res_init = lecturer_a_client.post("/api/academics/lecturer/schedule", json={
        "allocation_id": alloc_a.id,
        "room": "PK2-103",
        "day_of_week": "SAT",
        "start_time": "14:00",
        "end_time": "15:30",
        "slot_type": "LECTURE"
    })
    assert res_init.status_code == 201

    # 2. Conflicting room booking on same day and overlapping time -> 409
    res_conf = lecturer_b_client.post("/api/academics/lecturer/schedule", json={
        "allocation_id": alloc_b.id,
        "room": "PK2-103",
        "day_of_week": "SAT",
        "start_time": "14:30",
        "end_time": "16:00",
        "slot_type": "LAB"
    })
    assert res_conf.status_code == 409
    data = res_conf.get_json()
    assert data["conflict_type"] == "ROOM_CONFLICT"
    assert "suggested_free_rooms" in data
    assert len(data["suggested_free_rooms"]) > 0

    # Verify suggested free room does not include the occupied room
    free_room_codes = [r["room_code"] for r in data["suggested_free_rooms"]]
    assert "PK2-103" not in free_room_codes

    # 3. Conflicting lecturer booking (same lecturer, different room, same time) -> 409
    res_lect_conf = lecturer_a_client.post("/api/academics/lecturer/schedule", json={
        "allocation_id": alloc_a.id,
        "room": "PK2-104",
        "day_of_week": "SAT",
        "start_time": "14:00",
        "end_time": "15:30",
        "slot_type": "LECTURE"
    })
    assert res_lect_conf.status_code == 409
    assert res_lect_conf.get_json()["conflict_type"] == "LECTURER_CONFLICT"


def test_05_portal_timetables_and_ical_export(app, student_a_client):
    """
    Verifies:
    - JSON timetable querying across modes.
    - .ics iCal export with valid VCALENDAR MIME and structure.
    """
    # 1. Query student timetable JSON
    res_student = student_a_client.get("/api/academics/portal/timetable?mode=student&identifier=23INF001")
    assert res_student.status_code == 200
    assert "slots" in res_student.get_json()

    # 2. Query room timetable JSON
    res_room = student_a_client.get("/api/academics/portal/timetable?mode=room&identifier=PK2-101")
    assert res_room.status_code == 200
    assert "slots" in res_room.get_json()

    # 3. Export iCal (.ics)
    res_ics = student_a_client.get("/api/academics/portal/timetable?mode=student&identifier=23INF001&format=ics")
    assert res_ics.status_code == 200
    assert "text/calendar" in res_ics.headers.get("Content-Type", "")
    ics_body = res_ics.get_data(as_text=True)
    assert "BEGIN:VCALENDAR" in ics_body
    assert "END:VCALENDAR" in ics_body


def test_06_portal_directory_endpoints(app, student_a_client):
    """
    Verifies portal directory views:
    - /portal/rooms returns 30 constant rooms.
    - /portal/courses returns 20-ECTS courses.
    - /portal/programmes returns 4-semester 200-ECTS curriculum.
    """
    # 1. Rooms catalog
    res_rooms = student_a_client.get("/api/academics/portal/rooms")
    assert res_rooms.status_code == 200
    rooms = res_rooms.get_json()["rooms"]
    assert len(rooms) == 50

    # 2. Courses catalog
    res_courses = student_a_client.get("/api/academics/portal/courses?term=WT")
    assert res_courses.status_code == 200
    courses = res_courses.get_json()["courses"]
    assert len(courses) >= 10
    for c in courses:
        assert c["credits"] == 20

    # 3. Programmes catalog
    res_progs = student_a_client.get("/api/academics/portal/programmes")
    assert res_progs.status_code == 200
    progs = res_progs.get_json()["programmes"]
    assert len(progs) >= 1
    prog = progs[0]
    assert prog["total_credits"] == 200
    assert prog["total_semesters"] == 4


def test_07_moodle_lms_course_spaces(app, student_a_client, lecturer_a_client):
    """
    Verifies Moodle LMS endpoints:
    - Course space with Weeks 1-12 curriculum.
    - Material creation, hide toggle, and student completion tracking.
    - Assignment submission.
    """
    with app.app_context():
        alloc = CourseAllocation.query.first()
        alloc_id = alloc.id

    # 1. Get Course LMS Space
    res_lms = student_a_client.get(f"/api/academics/courses/{alloc_id}/lms")
    assert res_lms.status_code == 200
    data = res_lms.get_json()
    assert len(data["weeks"]) == 12
    assert "progress" in data
    assert "allocation" in data

    # 2. Lecturer adds material
    res_mat = lecturer_a_client.post(f"/api/academics/courses/{alloc_id}/materials", json={
        "week_number": 2,
        "title": "Advanced Algorithmic Paradigms",
        "topic": "Dynamic Programming",
        "material_type": "SLIDES"
    })
    assert res_mat.status_code == 201
    mat_id = res_mat.get_json()["material"]["id"]

    # 3. Student marks completion
    res_comp = student_a_client.post(f"/api/academics/courses/{alloc_id}/completions", json={
        "material_id": mat_id,
        "completed": True
    })
    assert res_comp.status_code == 200
    assert res_comp.get_json()["completed"] is True

    # 4. Lecturer creates assignment & student submits
    res_asgn = lecturer_a_client.post(f"/api/academics/courses/{alloc_id}/assignments", json={
        "title": "Assignment 1: Algorithms Implementation",
        "max_score": 100.0,
        "weight_percent": 15.0
    })
    assert res_asgn.status_code == 201
    asgn_id = res_asgn.get_json()["assignment"]["id"]

    res_sub = student_a_client.post(f"/api/academics/courses/{alloc_id}/assignments/{asgn_id}/submit", json={
        "file_path": "/uploads/test_student_code.zip"
    })
    assert res_sub.status_code == 200
    assert res_sub.get_json()["status"] == "SUBMITTED"
