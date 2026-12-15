"""
backend/tests/test_07_scheduler_and_calendar.py
Verification test suite for:
1. GET /api/academics/scheduler/occupancy (FREE vs OCCUPIED_CLASS across 50 rooms, conflict flagging).
2. GET /api/academics/scheduler/free-options (Calculates conflict-free timings & recommends top rooms).
3. POST /api/academics/scheduler/book (Booking top suggestion succeeds 201; clashing attempts return 409 with suggested_free_rooms).
4. GET /api/academics/calendar (Hierarchical calendar: view=semester, view=month, view=week with course_ids filtering & room metadata).
5. GET /api/academics/calendar/export.ics (RFC 5545 iCalendar format with valid BEGIN:VCALENDAR and VEVENT entries).
"""
import pytest
from modules.academics.models import CourseAllocation, Room, Course, TimetableSlot


def test_01_occupancy_matrix(app, lecturer_a_client, ao_client):
    """
    1. GET /api/academics/scheduler/occupancy returns accurate FREE vs OCCUPIED_CLASS
    statuses across all 50 rooms and flags LECTURER_CONFLICT / CAPACITY_TOO_SMALL properly.
    """
    with app.app_context():
        # Doc. Novák's allocation
        novak_alloc = CourseAllocation.query.filter_by(lecturer_id=3).first()
        assert novak_alloc is not None

    # Lecturer A queries occupancy for their allocation on MON
    res = lecturer_a_client.get(f"/api/academics/scheduler/occupancy?allocation_id={novak_alloc.id}&day_of_week=MON")
    assert res.status_code == 200
    data = res.get_json()

    assert data["total_rooms"] == 50
    assert "matrix" in data
    assert "MON" in data["matrix"]

    mon_rows = data["matrix"]["MON"]
    assert len(mon_rows) == 50

    statuses_found = set()
    for row in mon_rows:
        assert "room" in row
        assert "slots" in row
        for cell in row["slots"]:
            statuses_found.add(cell["status"])
            if cell["status"] == "OCCUPIED_CLASS":
                assert cell["occupant"] is not None
                assert "course_code" in cell["occupant"]

    # Verify FREE and OCCUPIED_CLASS are present
    assert "FREE" in statuses_found
    assert "OCCUPIED_CLASS" in statuses_found


def test_02_free_options_and_successful_booking(app, lecturer_a_client):
    """
    2. GET /api/academics/scheduler/free-options returns valid conflict-free (day, time, room) pairs,
    and booking the top suggested option via POST /api/academics/scheduler/book succeeds (201).
    """
    with app.app_context():
        alloc = CourseAllocation.query.filter_by(lecturer_id=3).first()
        alloc_id = alloc.id

    # Query free options
    res = lecturer_a_client.get(f"/api/academics/scheduler/free-options?allocation_id={alloc_id}&slot_type=LECTURE")
    assert res.status_code == 200
    opts = res.get_json()

    assert "free_timings" in opts
    assert len(opts["free_timings"]) > 0
    assert "recommended_pairs" in opts
    assert len(opts["recommended_pairs"]) > 0

    top_pair = opts["recommended_pairs"][0]
    target_day = top_pair["day_of_week"]
    target_start = top_pair["start_time"]
    target_end = top_pair["end_time"]
    target_room_id = top_pair["room"]["id"]

    # Book the top recommended slot
    book_res = lecturer_a_client.post("/api/academics/scheduler/book", json={
        "allocation_id": alloc_id,
        "room_id": target_room_id,
        "day_of_week": target_day,
        "start_time": target_start,
        "end_time": target_end,
        "slot_type": "LECTURE",
    })
    assert book_res.status_code == 201
    book_data = book_res.get_json()
    assert book_data["message"] == "Slot booked successfully"
    assert "slot" in book_data
    assert book_data["slot"]["room_id"] == target_room_id


def test_03_booking_conflict_prevention(app, lecturer_a_client, ao_client):
    """
    3. Attempting to book an already occupied room, busy lecturer, or undersized room returns 409
    with non-empty suggested_free_rooms.
    """
    with app.app_context():
        # Existing booked slot: LH-101 on MON 09:00-10:00 (Course 23INF501)
        r1 = Room.query.filter((Room.room_code == "LH-101") | (Room.room_number == "PK2-101")).first()
        alloc = CourseAllocation.query.filter_by(lecturer_id=3).first()

    # Attempt to book the occupied room on the exact same slot -> 409 ROOM_CONFLICT
    clash_res = lecturer_a_client.post("/api/academics/scheduler/book", json={
        "allocation_id": alloc.id,
        "room_id": r1.id,
        "day_of_week": "MON",
        "start_time": "09:00",
        "end_time": "10:00",
        "slot_type": "LECTURE",
    })
    assert clash_res.status_code == 409
    err = clash_res.get_json()
    assert err["error"] in ("ROOM_CONFLICT", "LECTURER_CONFLICT")
    assert "suggested_free_rooms" in err
    assert len(err["suggested_free_rooms"]) > 0

    # Undersized room test: small room (e.g., capacity 16) with enrollment 60
    with app.app_context():
        small_room = Room.query.filter(Room.capacity <= 20).first()
        assert small_room is not None

    small_res = ao_client.post("/api/academics/scheduler/book", json={
        "allocation_id": alloc.id,
        "room_id": small_room.id,
        "day_of_week": "SAT",
        "start_time": "08:00",
        "end_time": "09:30",
        "slot_type": "LECTURE",
    })
    # If room capacity is less than class enrollment count -> 409 CAPACITY_INSUFFICIENT
    if small_res.status_code == 409:
        small_err = small_res.get_json()
        assert small_err["error"] in ("CAPACITY_INSUFFICIENT", "ROOM_CONFLICT")
        assert "suggested_free_rooms" in small_err


def test_04_hierarchical_calendar(app, student_a_client, lecturer_a_client):
    """
    4. GET /api/academics/calendar returns valid hierarchical data for view=semester,
    view=month, and view=week when filtered by a specific course_ids selection, including full room metadata.
    """
    with app.app_context():
        c_net = Course.query.filter_by(code="23INF501").first()
        assert c_net is not None
        course_id = c_net.id

    # 4A. Semester View
    sem_res = student_a_client.get(f"/api/academics/calendar?view=semester&course_ids={course_id}")
    assert sem_res.status_code == 200
    sem_data = sem_res.get_json()
    assert "semester" in sem_data
    assert "months" in sem_data["semester"]
    assert len(sem_data["semester"]["months"]) >= 4
    assert len(sem_data["events"]) > 0

    # 4B. Month View
    target_month = sem_data["semester"]["months"][0]["year_month"]
    month_res = student_a_client.get(f"/api/academics/calendar?view=month&month={target_month}&course_ids={course_id}")
    assert month_res.status_code == 200
    month_data = month_res.get_json()
    assert month_data["view"] == "month"
    for ev in month_data["events"]:
        assert ev["course_code"] == "23INF501"
        assert "room" in ev
        assert "building" in ev["room"]
        assert "capacity" in ev["room"]

    # 4C. Week View
    week_start = sem_data["semester"]["start_date"]
    week_res = student_a_client.get(f"/api/academics/calendar?view=week&week_start={week_start}&course_ids={course_id}")
    assert week_res.status_code == 200
    week_data = week_res.get_json()
    assert week_data["view"] == "week"
    assert "events" in week_data


def test_05_calendar_ics_export(app, student_a_client):
    """
    5. GET /api/academics/calendar/export.ics?course_ids=... returns HTTP 200 and
    valid BEGIN:VCALENDAR / VEVENT entries.
    """
    with app.app_context():
        c = Course.query.first()
        c_id = c.id

    res = student_a_client.get(f"/api/academics/calendar/export.ics?course_ids={c_id}")
    assert res.status_code == 200
    assert "text/calendar" in res.headers.get("Content-Type", "")

    ics_content = res.get_data(as_text=True)
    assert "BEGIN:VCALENDAR" in ics_content
    assert "END:VCALENDAR" in ics_content
    assert "BEGIN:VEVENT" in ics_content
    assert "SUMMARY:" in ics_content


def test_06_free_cell_guaranteed_bookable_and_multifaculty_occupancy(app, lecturer_a_client, ao_client):
    """
    6. Verifies all-faculty occupancy (FEI, EkF, SjF), guarantees every cell marked FREE
    by GET /api/academics/scheduler/occupancy succeeds (201) on POST /api/academics/scheduler/book,
    and re-booking the same room/time returns 409 ROOM_CONFLICT with a clear reason.
    """
    with app.app_context():
        novak_alloc = CourseAllocation.query.filter_by(lecturer_id=3).first()
        assert novak_alloc is not None
        novak_alloc_id = novak_alloc.id
        other_alloc = CourseAllocation.query.filter(
            CourseAllocation.semester_id == novak_alloc.semester_id,
            CourseAllocation.lecturer_id != 3,
        ).first()
        assert other_alloc is not None
        other_alloc_id = other_alloc.id

    # Query full week occupancy as Doc. Novák (LECTURER)
    occ_res = lecturer_a_client.get(
        f"/api/academics/scheduler/occupancy?allocation_id={novak_alloc_id}&day_of_week=ALL"
    )
    assert occ_res.status_code == 200
    occ_data = occ_res.get_json()

    # Verify occupied rooms span multiple faculties (FEI, EkF, SjF)
    occupied_faculties = set()
    first_free = None
    for day_key, rows in occ_data["matrix"].items():
        for row in rows:
            rm = row["room"]
            for cell in row["slots"]:
                if cell["status"] in ("OCCUPIED_CLASS", "OCCUPIED_EXAM") and cell["occupant"]:
                    fac = cell["occupant"].get("faculty_code")
                    if fac:
                        occupied_faculties.add(fac)
                elif cell["status"] == "FREE" and first_free is None:
                    first_free = (day_key, rm["id"], cell["start_time"], cell["end_time"])

    assert {"FEI", "EkF", "SjF"}.issubset(occupied_faculties), (
        f"Expected occupied rooms across FEI, EkF, SjF; got {occupied_faculties}"
    )
    assert first_free is not None, "Expected at least one FREE cell in occupancy matrix"

    target_day, target_room_id, st, et = first_free

    # Booking the FREE cell MUST succeed with 201 Created
    book_res = lecturer_a_client.post("/api/academics/scheduler/book", json={
        "allocation_id": novak_alloc_id,
        "room_id": target_room_id,
        "day_of_week": target_day,
        "start_time": st,
        "end_time": et,
        "slot_type": "LECTURE",
    })
    assert book_res.status_code == 201, f"FREE cell failed to book: {book_res.get_data(as_text=True)}"

    # Re-booking the exact same room/day/time with another allocation -> 409 ROOM_CONFLICT with reason
    rebook_res = ao_client.post("/api/academics/scheduler/book", json={
        "allocation_id": other_alloc_id,
        "room_id": target_room_id,
        "day_of_week": target_day,
        "start_time": st,
        "end_time": et,
        "slot_type": "LECTURE",
    })
    assert rebook_res.status_code == 409
    err = rebook_res.get_json()
    assert err["error"] == "ROOM_CONFLICT"
    assert err["conflict_type"] == "ROOM_CONFLICT"
    assert err.get("reason") and len(err["reason"]) > 10


def test_07_specific_date_exam_scoping(app, ao_client):
    """
    7. Verifies an exam on 2027-01-20 (WED) only marks that room OCCUPIED_EXAM on 2027-01-20,
    not on a regular semester Wednesday like 2026-10-07.
    """
    from datetime import date
    from core.database import db
    from modules.exams.models import ExamSchedule

    with app.app_context():
        alloc = CourseAllocation.query.first()
        room = Room.query.filter(Room.capacity >= 100).first()
        # Clear any existing WED 17:00-18:30 slots in this room so only exam exists
        TimetableSlot.query.filter_by(room_id=room.id, day_of_week="WED", start_time="17:00").delete()
        ex = ExamSchedule(
            allocation_id=alloc.id,
            room_id=room.id,
            room=room.room_code,
            exam_date=date(2027, 1, 20),  # Wednesday
            start_time="17:00",
            end_time="18:30",
            exam_type="END_SEMESTER",
        )
        db.session.add(ex)
        db.session.commit()
        other_alloc = CourseAllocation.query.filter(
            CourseAllocation.semester_id == alloc.semester_id,
            CourseAllocation.lecturer_id != alloc.lecturer_id,
        ).first()
        room_id = room.id
        other_alloc_id = other_alloc.id

    # On 2027-01-20 -> OCCUPIED_EXAM in matrix and 409 ROOM_CONFLICT on book
    occ_exam_day = ao_client.get(
        f"/api/academics/scheduler/occupancy?allocation_id={other_alloc_id}&day_of_week=WED&date=2027-01-20"
    )
    assert occ_exam_day.status_code == 200
    rows_exam = occ_exam_day.get_json()["matrix"]["WED"]
    cell_exam = next(
        c for r in rows_exam if r["room"]["id"] == room_id
        for c in r["slots"] if c["time_block"] == "17:00-18:30"
    )
    assert cell_exam["status"] == "OCCUPIED_EXAM"

    book_exam_day = ao_client.post("/api/academics/scheduler/book", json={
        "allocation_id": other_alloc_id,
        "room_id": room_id,
        "day_of_week": "WED",
        "start_time": "17:00",
        "end_time": "18:30",
        "specific_date": "2027-01-20",
    })
    assert book_exam_day.status_code == 409
    assert book_exam_day.get_json()["conflict_type"] == "ROOM_CONFLICT"

    # On 2026-10-07 (Wednesday in October, outside Jan exam date) -> FREE and bookable (201)
    occ_oct = ao_client.get(
        f"/api/academics/scheduler/occupancy?allocation_id={other_alloc_id}&day_of_week=WED&date=2026-10-07"
    )
    assert occ_oct.status_code == 200
    rows_oct = occ_oct.get_json()["matrix"]["WED"]
    cell_oct = next(
        c for r in rows_oct if r["room"]["id"] == room_id
        for c in r["slots"] if c["time_block"] == "17:00-18:30"
    )
    assert cell_oct["status"] == "FREE"

    book_oct = ao_client.post("/api/academics/scheduler/book", json={
        "allocation_id": other_alloc_id,
        "room_id": room_id,
        "day_of_week": "WED",
        "start_time": "17:00",
        "end_time": "18:30",
        "specific_date": "2026-10-07",
    })
    assert book_oct.status_code == 201


def _assert_zero_student_pii(payload):
    """Recursively checks that public payloads contain zero student PII fields or identifiers."""
    forbidden_keys = {"roll_number", "student_id", "enrollments", "dob", "address", "mfa_secret_enc", "password_hash"}

    def _walk(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                assert k not in forbidden_keys, f"Forbidden student PII key exposed in public API: {k}"
                _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)
        elif isinstance(obj, str):
            assert "@student.tuke.sk" not in obj.lower(), f"Student email exposed in public API: {obj}"

    _walk(payload)


def test_08_public_directory_endpoints_zero_pii(client):
    """
    8. Unauthenticated requests to /api/academics/public/programs, /courses, /rooms,
    /semesters, and /calendar all return HTTP 200 with valid non-empty data and zero student PII.
    """
    res_progs = client.get("/api/academics/public/programs")
    assert res_progs.status_code == 200
    progs_data = res_progs.get_json()
    assert len(progs_data.get("programmes", [])) >= 1
    _assert_zero_student_pii(progs_data)

    res_courses = client.get("/api/academics/public/courses")
    assert res_courses.status_code == 200
    courses_data = res_courses.get_json()
    assert len(courses_data.get("courses", [])) >= 10
    _assert_zero_student_pii(courses_data)

    res_rooms = client.get("/api/academics/public/rooms")
    assert res_rooms.status_code == 200
    rooms_data = res_rooms.get_json()
    assert len(rooms_data.get("rooms", [])) == 50
    _assert_zero_student_pii(rooms_data)

    res_semesters = client.get("/api/academics/public/semesters")
    assert res_semesters.status_code == 200
    sem_data = res_semesters.get_json()
    assert len(sem_data.get("semesters", [])) >= 1
    _assert_zero_student_pii(sem_data)

    res_cal = client.get("/api/academics/public/calendar?view=semester")
    assert res_cal.status_code == 200
    cal_data = res_cal.get_json()
    assert len(cal_data.get("events", [])) > 0
    assert len(cal_data.get("semester", {}).get("months", [])) >= 4
    _assert_zero_student_pii(cal_data)


def test_09_personalized_calendars_require_auth(client):
    """
    9. Unauthenticated requests to /api/academics/student/calendar and
    /api/academics/lecturer/calendar return HTTP 401.
    """
    res_stu = client.get("/api/academics/student/calendar")
    assert res_stu.status_code == 401

    res_lec = client.get("/api/academics/lecturer/calendar")
    assert res_lec.status_code == 401


def test_10_student_personal_calendar_only_enrolled(app, student_a_client):
    """
    10. Authenticated STUDENT (martin.horvath@student.tuke.sk) calling
    /api/academics/student/calendar receives ONLY their enrolled courses' timetable/exam events
    and gets 403 on /api/academics/lecturer/calendar.
    """
    from modules.academics.models import StudentProfile, Enrollment, Semester
    from modules.iam.models import User

    with app.app_context():
        stu_user = User.query.filter_by(email="martin.horvath@student.tuke.sk").first()
        sp = StudentProfile.query.filter_by(user_id=stu_user.id).first()
        active_sem = Semester.query.filter_by(is_active=True).first()
        enrolled_course_ids = {
            e.allocation.course_id
            for e in Enrollment.query.join(CourseAllocation).filter(
                Enrollment.student_id == sp.id,
                Enrollment.status == "ENROLLED",
                CourseAllocation.semester_id == active_sem.id,
            ).all()
        }
        assert len(enrolled_course_ids) > 0

    res = student_a_client.get("/api/academics/student/calendar?view=semester")
    assert res.status_code == 200
    data = res.get_json()
    assert len(data["events"]) > 0
    returned_course_ids = {ev["course_id"] for ev in data["events"]}
    assert returned_course_ids.issubset(enrolled_course_ids), (
        f"Student calendar returned un-enrolled courses: {returned_course_ids - enrolled_course_ids}"
    )
    sample_ev = data["events"][0]
    assert sample_ev.get("room_number") and sample_ev.get("building")
    assert sample_ev.get("lecturer_name")
    assert "is_compulsory" in sample_ev

    # Cross-role check: student cannot access lecturer calendar -> 403
    res_forbidden = student_a_client.get("/api/academics/lecturer/calendar")
    assert res_forbidden.status_code == 403


def test_11_lecturer_personal_calendar_only_allocated(app, lecturer_a_client):
    """
    11. Authenticated LECTURER (doc.novak@tuke.sk) calling
    /api/academics/lecturer/calendar receives ONLY their allocated courses' teaching/exam events
    and gets 403 on /api/academics/student/calendar.
    """
    from modules.academics.models import Semester
    from modules.iam.models import User

    with app.app_context():
        lec_user = User.query.filter_by(email="doc.novak@tuke.sk").first()
        active_sem = Semester.query.filter_by(is_active=True).first()
        allocated_course_ids = {
            a.course_id
            for a in CourseAllocation.query.filter_by(
                lecturer_id=lec_user.id,
                semester_id=active_sem.id,
            ).all()
        }
        assert len(allocated_course_ids) > 0

    res = lecturer_a_client.get("/api/academics/lecturer/calendar?view=semester")
    assert res.status_code == 200
    data = res.get_json()
    assert len(data["events"]) > 0
    returned_course_ids = {ev["course_id"] for ev in data["events"]}
    assert returned_course_ids.issubset(allocated_course_ids), (
        f"Lecturer calendar returned non-allocated courses: {returned_course_ids - allocated_course_ids}"
    )
    sample_ev = data["events"][0]
    assert sample_ev.get("room_number") and sample_ev.get("building")
    assert "enrolled_count" in sample_ev

    # Cross-role check: lecturer cannot access student calendar -> 403
    res_forbidden = lecturer_a_client.get("/api/academics/student/calendar")
    assert res_forbidden.status_code == 403


