import requests

BASE_URL = 'http://localhost:59895'

def run_tests():
    print("=== STEP 8 INTEGRATION & ACCEPTANCE TEST SUITE ===")
    
    # 1. Aarav (Eligible Student)
    s_aarav = requests.Session()
    login_res = s_aarav.post(f"{BASE_URL}/api/iam/auth/login", json={
        "identifier": "martin.horvath@student.tuke.sk",
        "password": "Mais@2026"
    })
    assert login_res.status_code == 200, f"Aarav login failed: {login_res.text}"
    user_data = login_res.json()
    print(f"1. Aarav logged in: {user_data.get('user', {}).get('full_name')}, role={user_data.get('role')}")
    
    dash_res = s_aarav.get(f"{BASE_URL}/api/academics/student/dashboard")
    assert dash_res.status_code == 200, f"Aarav dash failed: {dash_res.text}"
    dash = dash_res.json()
    attendance_pct = dash["overall_attendance"]["percentage"]
    print(f"   Aarav attendance: {attendance_pct}%, Defaulter: {dash['overall_attendance']['below_threshold']}")
    assert attendance_pct >= 75.0, "Aarav should have >= 75% attendance"
    
    courses_res = s_aarav.get(f"{BASE_URL}/api/academics/student/courses")
    assert courses_res.status_code == 200, f"Aarav courses failed: {courses_res.text}"
    courses = courses_res.json()
    print(f"   Aarav enrolled courses: {len(courses.get('enrolled_courses', []))}")
    
    exams_res = s_aarav.get(f"{BASE_URL}/api/exams/student/overview")
    assert exams_res.status_code == 200, f"Aarav exams overview failed: {exams_res.text}"
    exams = exams_res.json()
    print(f"   Aarav Hall Ticket Eligible: {exams['hall_ticket_eligibility']['eligible']}")
    assert exams["hall_ticket_eligibility"]["eligible"] == True, "Aarav must be eligible for Hall Ticket"
    
    # Check Aarav can download hall ticket
    ht_res = s_aarav.get(f"{BASE_URL}/api/exams/student/hall-ticket")
    assert ht_res.status_code == 200, f"Aarav hall ticket download failed: {ht_res.status_code}"
    assert ht_res.headers.get("content-type") == "application/pdf", "Should return PDF"
    print(f"   Aarav Hall Ticket PDF generated successfully ({len(ht_res.content)} bytes)")
    
    # 2. Priya (Defaulter Student - Attendance < 75% & Unpaid Fee)
    s_priya = requests.Session()
    login_p = s_priya.post(f"{BASE_URL}/api/iam/auth/login", json={
        "identifier": "elena.tothova@student.tuke.sk",
        "password": "Mais@2026"
    })
    assert login_p.status_code == 200, f"Priya login failed: {login_p.text}"
    p_dash = s_priya.get(f"{BASE_URL}/api/academics/student/dashboard").json()
    p_pct = p_dash["overall_attendance"]["percentage"]
    print(f"2. Priya logged in. Attendance: {p_pct}%, Defaulter: {p_dash['overall_attendance']['below_threshold']}")
    assert p_pct < 75.0, "Priya should have < 75% attendance"
    assert p_dash["overall_attendance"]["below_threshold"] == True, "Priya must be flagged as defaulter"
    
    p_exams = s_priya.get(f"{BASE_URL}/api/exams/student/overview").json()
    print(f"   Priya Hall Ticket Eligible: {p_exams['hall_ticket_eligibility']['eligible']}")
    print(f"   Priya Blocking Reasons: {p_exams['hall_ticket_eligibility']['blocking_reasons']}")
    assert p_exams["hall_ticket_eligibility"]["eligible"] == False, "Priya Hall Ticket must be blocked"
    assert len(p_exams["hall_ticket_eligibility"]["blocking_reasons"]) > 0, "Must have blocking reasons"
    
    # 3. Dr. Anita (Lecturer)
    s_lec = requests.Session()
    login_lec = s_lec.post(f"{BASE_URL}/api/iam/auth/login", json={
        "identifier": "doc.novak@tuke.sk",
        "password": "Mais@2026"
    })
    assert login_lec.status_code == 200, f"Lecturer login failed: {login_lec.text}"
    lec_courses = s_lec.get(f"{BASE_URL}/api/academics/lecturer/courses").json()
    courses_list = lec_courses.get("courses", [])
    print(f"3. Dr. Anita logged in. Allocated courses: {len(courses_list)}")
    assert len(courses_list) > 0, "Lecturer must have allocated courses"
    
    alloc_id = courses_list[0]["allocation_id"]
    roster_res = s_lec.get(f"{BASE_URL}/api/academics/lecturer/courses/{alloc_id}/roster")
    assert roster_res.status_code == 200
    print(f"   Course roster fetched: {len(roster_res.json().get('roster', []))} students")
    
    # Mentees
    mentees_res = s_lec.get(f"{BASE_URL}/api/academics/lecturer/mentees")
    assert mentees_res.status_code == 200
    print(f"   Assigned mentees: {len(mentees_res.json().get('mentees', []))}")
    
    # 4. Strict Role Isolation / 403 Forbidden check
    # Student Priya attempts to access lecturer courses
    blocked_res = s_priya.get(f"{BASE_URL}/api/academics/lecturer/courses")
    print(f"4. Student accessing Lecturer API status: {blocked_res.status_code}")
    assert blocked_res.status_code == 403, f"Expected 403 Forbidden, got {blocked_res.status_code}"
    
    # 5. Public Direct Verification
    v_res = requests.post(f"{BASE_URL}/api/exams/public/verify", json={
        "roll_number": "23INF001",
        "requester_org": "Deloitte India Credentialing",
        "requester_email": "verify@deloitte.com"
    })
    assert v_res.status_code in (201, 202), f"Public verify submit failed: {v_res.text}"
    print(f"5. Public verification submitted: {v_res.json().get('status')}")
    
    print("\n=== ALL STEP 8 VERIFICATION TESTS PASSED SUCCESSFULLY! ===")

if __name__ == "__main__":
    run_tests()
