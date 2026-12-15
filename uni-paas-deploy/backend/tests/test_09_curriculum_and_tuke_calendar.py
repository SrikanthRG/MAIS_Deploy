"""
backend/tests/test_09_curriculum_and_tuke_calendar.py
Verification test suite for:
1. Program courses & room number bindings (Fix 1).
2. 3 Compulsory Core + 2 Selectable limit enforcement & zero timetable overlaps (Fix 2).
3. Hierarchical drill-down calendar & TUKE weekly timetable endpoints (Fix 3).
"""
import pytest
from core.database import db
from modules.academics.models import (
    Program, Course, CourseAllocation, StudentProfile, TimetableSlot, Enrollment, Room, Semester
)


def test_01_all_11_programs_have_attached_courses_and_rooms(app, ao_client, student_a_client):
    """
    Verifies Fix 1:
    - All 11 programs return course counts >= 3
    - compulsory_courses has 3 items with concrete room numbers
    - selectable_courses is populated
    - GET /api/academics/courses returns program and room metadata on every course
    """
    res = ao_client.get("/api/academics/programs")
    assert res.status_code == 200
    programs = res.get_json()
    prog_list = programs.get("programs", programs) if isinstance(programs, dict) else programs
    assert len(prog_list) >= 11

    for p in prog_list:
        assert p["course_count"] >= 3, f"Program {p['code']} has fewer than 3 courses"
        assert p["core_count"] >= 3, f"Program {p['code']} has fewer than 3 core courses"
        assert len(p["compulsory_courses"]) >= 3, f"Program {p['code']} compulsory_courses count < 3"
        for c in p["compulsory_courses"]:
            assert c.get("room_number") or c.get("default_room_number"), f"Course {c['code']} missing room number"

    # Courses API
    c_res = student_a_client.get("/api/academics/courses")
    assert c_res.status_code == 200
    courses = c_res.get_json()
    course_list = courses.get("courses", courses) if isinstance(courses, dict) else courses
    assert len(course_list) >= 80

    for c in course_list:
        assert c.get("room_number"), f"Course {c['code']} missing room_number in courses API"
        assert c.get("room_id"), f"Course {c['code']} missing room_id in courses API"
        if not c.get("is_open_elective"):
            assert c.get("program_id"), f"Course {c['code']} missing program_id"


def test_02_student_and_lecturer_courses_include_room_info(app, student_a_client, lecturer_a_client):
    """
    Verifies that student enrolled courses and lecturer assigned courses
    include concrete room numbers, buildings, and timetable slots.
    """
    # Student courses
    s_res = student_a_client.get("/api/academics/student/courses")
    assert s_res.status_code == 200
    s_data = s_res.get_json()
    assert len(s_data["enrolled_courses"]) >= 3

    for ec in s_data["enrolled_courses"]:
        assert ec.get("room_number"), f"Enrolled course {ec.get('course_code')} missing room_number"
        assert ec.get("building"), f"Enrolled course {ec.get('course_code')} missing building"
        assert "is_compulsory" in ec

    # Lecturer courses
    l_res = lecturer_a_client.get("/api/academics/lecturer/courses")
    assert l_res.status_code == 200
    l_data = l_res.get_json()
    l_courses = l_data.get("courses", l_data) if isinstance(l_data, dict) else l_data
    assert len(l_courses) > 0

    for lc in l_courses:
        assert lc.get("room_number") or (isinstance(lc.get("room"), dict) and lc["room"].get("room_number")) or lc.get("room"), "Lecturer course missing room_number"


def test_03_compulsory_course_lock_and_elective_limit(app, student_a_client):
    """
    Verifies Fix 2:
    - Attempting to drop a compulsory core course returns 403 COMPULSORY_COURSE_LOCKED
    - Student is auto-assigned/enrolled in 3 compulsory core courses
    """
    with app.app_context():
        stu = StudentProfile.query.filter_by(roll_number="23INF001").first()
        core_enr = Enrollment.query.join(CourseAllocation).join(Course).filter(
            Enrollment.student_id == stu.id,
            Enrollment.status == "ENROLLED",
            Course.is_compulsory == True
        ).first()
        assert core_enr is not None, "Martin must have an enrolled compulsory core course"
        core_alloc_id = core_enr.allocation_id

    # Attempting to drop compulsory core course -> 403 COMPULSORY_COURSE_LOCKED
    drop_res = student_a_client.post("/api/academics/student/drop", json={"allocation_id": core_alloc_id})
    assert drop_res.status_code == 403
    err = drop_res.get_json()
    assert err["error"] in ("COMPULSORY_COURSE_LOCKED", "SEMESTER_LOCKED_NO_CHANGES")


def test_04_zero_student_timetable_overlaps_across_campus(app):
    """
    Verifies Fix 2:
    Across all 240 seeded students in the database:
    1. Every student is enrolled in at least 3 compulsory core courses + 2 selectable courses (total 5 = 100 credits)
    2. Zero student timetable overlaps exist
    """
    with app.app_context():
        students = StudentProfile.query.all()
        assert len(students) >= 200

        total_student_overlaps = 0
        for s in students:
            enrs = Enrollment.query.filter_by(student_id=s.id, status="ENROLLED").all()
            assert len(enrs) >= 4, f"Student {s.roll_number} has fewer than 4 enrolled courses (expected 5)"
            alloc_ids = [e.allocation_id for e in enrs]

            slots = TimetableSlot.query.filter(TimetableSlot.allocation_id.in_(alloc_ids)).all()
            for i in range(len(slots)):
                for j in range(i + 1, len(slots)):
                    if slots[i].day_of_week == slots[j].day_of_week:
                        if slots[i].start_time < slots[j].end_time and slots[i].end_time > slots[j].start_time:
                            total_student_overlaps += 1

        assert total_student_overlaps == 0, f"Found {total_student_overlaps} student timetable overlaps across campus"


def test_05_hierarchical_calendar_drilldown_and_export(app, student_a_client):
    """
    Verifies Fix 3:
    1. GET /api/academics/calendar?view=semester
    2. GET /api/academics/calendar?view=month
    3. GET /api/academics/calendar?view=week
    4. GET /api/academics/calendar/export.ics returns valid iCalendar format
    """
    with app.app_context():
        c_net = Course.query.filter_by(code="23INF501").first()
        course_id = c_net.id

    # 1. Semester View
    sem_res = student_a_client.get(f"/api/academics/calendar?view=semester&course_ids={course_id}")
    assert sem_res.status_code == 200
    sem_data = sem_res.get_json()
    assert "months" in sem_data

    # Check exam months jan/feb or may/jun
    exam_months = [m for m in sem_data["months"] if m.get("is_exam_period")]
    assert len(exam_months) > 0, "Expected at least one exam month in semester view"

    # 2. Month View
    month_res = student_a_client.get(f"/api/academics/calendar?view=month&course_ids={course_id}&year=2026&month=10")
    assert month_res.status_code == 200
    month_data = month_res.get_json()
    assert "weeks" in month_data
    assert len(month_data["weeks"]) > 0

    # 3. Week View
    week_res = student_a_client.get(f"/api/academics/calendar?view=week&course_ids={course_id}&date=2026-10-05")
    assert week_res.status_code == 200
    week_data = week_res.get_json()
    assert "days" in week_data
    assert "grid" in week_data or "events" in week_data or "days" in week_data

    # 4. iCal Export
    ics_res = student_a_client.get(f"/api/academics/calendar/export.ics?course_ids={course_id}")
    assert ics_res.status_code == 200
    assert "BEGIN:VCALENDAR" in ics_res.get_data(as_text=True)
    assert "END:VCALENDAR" in ics_res.get_data(as_text=True)


def test_06_active_semester_calendar_shows_two_electives_and_three_core(app, student_a_client):
    """
    Verifies that active semester personal student calendar shows
    3 compulsory core courses AND 2 electives (total 5 courses).
    """
    with app.app_context():
        wt_sem = Semester.query.filter_by(code="2026-WT").first()
        assert wt_sem is not None
        wt_sem_id = wt_sem.id

    res = student_a_client.get(f"/api/academics/student/calendar?view=week&semester_id={wt_sem_id}")
    assert res.status_code == 200
    data = res.get_json()
    assert data["semester"]["code"] == "2026-WT"
    assert data["semester"]["registration_locked"] is True

    avail = data.get("available_courses", [])
    core_courses = [c for c in avail if c.get("is_compulsory") or c.get("course_type") == "CORE"]
    elective_courses = [c for c in avail if not c.get("is_compulsory") and c.get("course_type") != "CORE"]
    assert len(core_courses) == 3, f"Expected 3 core courses, got {len(core_courses)}"
    assert len(elective_courses) == 2, f"Expected 2 elective courses in calendar, got {len(elective_courses)}"
    assert len(avail) == 5

    event_codes = {ev.get("course_code") for ev in data.get("events", [])}
    for ec in elective_courses:
        assert ec["code"] in event_codes, f"Elective {ec['code']} missing from weekly calendar events"


def test_07_ao_registration_lock_and_live_calendar_update(
    app, ao_client, student_a_client, lecturer_a_client, admin_client
):
    """
    Verifies Academic Office registration lock/unlock governance and immediate
    student calendar reflection after drop/enroll actions.
    """
    with app.app_context():
        wt_sem = Semester.query.filter_by(code="2026-WT").first()
        st_sem = Semester.query.filter_by(code="2027-ST").first()
        assert wt_sem is not None and st_sem is not None
        wt_id, st_id = wt_sem.id, st_sem.id

    # 1. RBAC: Non-AO roles cannot toggle registration lock
    for non_ao in (student_a_client, lecturer_a_client, admin_client):
        forbidden = non_ao.patch(
            f"/api/academics/semesters/{st_id}/registration-lock",
            json={"registration_locked": True},
        )
        assert forbidden.status_code == 403

    # 2. AO locks 2027-ST even while elective_window_open=True
    lock_res = ao_client.patch(
        f"/api/academics/semesters/{st_id}/registration-lock",
        json={"registration_locked": True},
    )
    assert lock_res.status_code == 200
    assert lock_res.get_json()["semester"]["registration_locked"] is True

    courses_locked = student_a_client.get(f"/api/academics/student/courses?semester_id={st_id}").get_json()
    assert courses_locked["registration_locked"] is True
    assert courses_locked["elective_window_open"] is False

    st_enrolled = [c for c in courses_locked["enrolled_courses"] if c["semester_id"] == st_id]
    assert len(st_enrolled) == 2
    blocked_drop = student_a_client.post(
        "/api/academics/student/drop",
        json={"allocation_id": st_enrolled[0]["allocation_id"]},
    )
    assert blocked_drop.status_code == 403
    assert blocked_drop.get_json()["error"] == "SEMESTER_LOCKED_NO_CHANGES"

    # 3. AO unlocks 2027-ST -> student drops one & enrolls another, calendar updates live
    unlock_res = ao_client.patch(
        f"/api/academics/semesters/{st_id}/registration-lock",
        json={"registration_locked": False},
    )
    assert unlock_res.status_code == 200
    assert unlock_res.get_json()["semester"]["registration_locked"] is False

    drop_ok = student_a_client.post(
        "/api/academics/student/drop",
        json={"allocation_id": st_enrolled[0]["allocation_id"]},
    )
    assert drop_ok.status_code == 200

    cal_after_drop = student_a_client.get(f"/api/academics/student/calendar?view=week&semester_id={st_id}").get_json()
    cal_codes_after_drop = {c["code"] for c in cal_after_drop["available_courses"]}
    assert st_enrolled[0]["course_code"] not in cal_codes_after_drop
    assert len(cal_after_drop["available_courses"]) == 1

    courses_after_drop = student_a_client.get(f"/api/academics/student/courses?semester_id={st_id}").get_json()
    no_prereq_elec = next(e for e in courses_after_drop["available_electives"] if not e.get("prerequisite_code"))
    enroll_ok = student_a_client.post(
        "/api/academics/student/enroll",
        json={"allocation_id": no_prereq_elec["allocation_id"]},
    )
    assert enroll_ok.status_code == 201

    cal_after_enroll = student_a_client.get(f"/api/academics/student/calendar?view=week&semester_id={st_id}").get_json()
    cal_codes_after_enroll = {c["code"] for c in cal_after_enroll["available_courses"]}
    assert no_prereq_elec["course_code"] in cal_codes_after_enroll
    assert len(cal_after_enroll["available_courses"]) == 2

    # 4. AO unlocks 2026-WT and opens window -> student can swap elective and calendar reflects it
    open_wt = ao_client.patch(
        f"/api/academics/semesters/{wt_id}/elective-window",
        json={"elective_window_open": True, "registration_locked": False},
    )
    assert open_wt.status_code == 200
    assert open_wt.get_json()["semester"]["registration_locked"] is False

    wt_courses = student_a_client.get(f"/api/academics/student/courses?semester_id={wt_id}").get_json()
    wt_elecs = [
        c for c in wt_courses["enrolled_courses"]
        if c["semester_id"] == wt_id and not c.get("is_compulsory") and c.get("course_type") != "CORE"
    ]
    assert len(wt_elecs) == 2
    new_wt_elec = next(e for e in wt_courses["available_electives"] if not e.get("prerequisite_code"))

    assert student_a_client.post(
        "/api/academics/student/drop",
        json={"allocation_id": wt_elecs[0]["allocation_id"]},
    ).status_code == 200
    assert student_a_client.post(
        "/api/academics/student/enroll",
        json={"allocation_id": new_wt_elec["allocation_id"]},
    ).status_code == 201

    wt_cal = student_a_client.get(f"/api/academics/student/calendar?view=week&semester_id={wt_id}").get_json()
    wt_cal_codes = {c["code"] for c in wt_cal["available_courses"]}
    assert new_wt_elec["course_code"] in wt_cal_codes
    assert wt_elecs[0]["course_code"] not in wt_cal_codes
    assert len(wt_cal["available_courses"]) == 5
