import requests
import base64
import hashlib
import hmac
import struct
import time
import csv
import io

BASE_URL = "http://localhost:59895"

def get_totp(secret_base32):
    key = base64.b32decode(secret_base32, casefold=True)
    counter = int(time.time() // 30)
    msg = struct.pack(">Q", counter)
    h = hmac.new(key, msg, hashlib.sha1).digest()
    o = h[19] & 15
    code = (struct.unpack(">I", h[o:o+4])[0] & 0x7fffffff) % 1000000
    return f"{code:06d}"

class MaisSession(requests.Session):
    def request(self, method, url, **kwargs):
        if method.upper() in ("POST", "PUT", "PATCH", "DELETE"):
            csrf_token = self.cookies.get("mais_csrf_token")
            if csrf_token:
                headers = kwargs.get("headers") or {}
                headers["X-CSRF-Token"] = csrf_token
                kwargs["headers"] = headers
        return super().request(method, url, **kwargs)

def run_tests():
    print("=== STEP 9 INTEGRATION & ACCEPTANCE TEST SUITE ===")

    # ─────────────────────────────────────────────────────────────────────────
    # 1. Academic Office (CoE) Flow with TOTP MFA
    # ─────────────────────────────────────────────────────────────────────────
    print("\n--- 1. Testing Academic Office Portal (office@tuke.sk) ---")
    s_coe = MaisSession()
    login_res = s_coe.post(f"{BASE_URL}/api/iam/auth/login", json={
        "identifier": "office@tuke.sk",
        "password": "Mais@2026"
    })
    assert login_res.status_code == 200, f"CoE login failed: {login_res.text}"
    login_data = login_res.json()
    if login_data.get("mfa_required"):
        challenge_token = login_data["mfa_challenge_token"]
        otp_code = get_totp("KRSXG5CTMVRXEZLUKRSXG5CTMVRXEZLU")
        mfa_res = s_coe.post(f"{BASE_URL}/api/iam/auth/mfa/verify", json={
            "mfa_challenge_token": challenge_token,
            "totp_code": otp_code
        })
        assert mfa_res.status_code == 200, f"CoE MFA verify failed: {mfa_res.text}"
        user_data = mfa_res.json()
    else:
        user_data = login_data
    assert user_data["role"] == "ACADEMIC_OFFICE"
    print(f"1. CoE logged in successfully: {user_data['user']['full_name']} ({user_data['role']})")

    # Tab 1: Programs & Semesters
    sem_res = s_coe.get(f"{BASE_URL}/api/academics/semesters")
    assert sem_res.status_code == 200
    semesters = sem_res.json().get("semesters", [])
    print(f"   Tab 1 Semesters fetched: {len(semesters)}")
    assert len(semesters) > 0

    # Tab 2: Timetable & 409 Conflict check
    alloc_res = s_coe.get(f"{BASE_URL}/api/academics/allocations")
    assert alloc_res.status_code == 200
    allocations = alloc_res.json().get("allocations", [])
    print(f"   Tab 2 Allocations fetched: {len(allocations)}")
    assert len(allocations) >= 2

    # Attempt to schedule a slot
    slot1_payload = {
        "allocation_id": allocations[0]["id"],
        "day_of_week": "MON",
        "room": "Hall-999",
        "slot_type": "LECTURE",
        "start_time": "09:00",
        "end_time": "10:00"
    }
    s1 = s_coe.post(f"{BASE_URL}/api/academics/timetable/slots", json=slot1_payload)
    assert s1.status_code in (201, 409), f"Unexpected status {s1.status_code}: {s1.text}"
    print(f"   Timetable Slot 1 scheduled (or existed): {s1.status_code}")

    # Schedule another allocation into same room & time -> Expect 409 TIMETABLE_CONFLICT
    slot2_payload = {
        "allocation_id": allocations[1]["id"],
        "day_of_week": "MON",
        "room": "Hall-999",
        "slot_type": "LECTURE",
        "start_time": "09:00",
        "end_time": "10:00"
    }
    s2 = s_coe.post(f"{BASE_URL}/api/academics/timetable/slots", json=slot2_payload)
    print(f"   Timetable conflict attempt status: {s2.status_code}")
    assert s2.status_code == 409, f"Expected 409 conflict, got: {s2.status_code} {s2.text}"
    conf_data = s2.json()
    assert conf_data.get("error") == "TIMETABLE_CONFLICT"
    print(f"   Conflicting Slot detected: {conf_data.get('conflict_type')}")

    # Tab 3: Exam schedules & Verifications
    exam_sched_res = s_coe.get(f"{BASE_URL}/api/exams/schedules")
    assert exam_sched_res.status_code == 200
    print(f"   Tab 3 Exam Schedules count: {len(exam_sched_res.json())}")

    # Tab 4: Regulatory Reports KPIV export
    report_res = s_coe.get(f"{BASE_URL}/api/exams/reports/export?report_type=pass_percentage&semester_id=1")
    assert report_res.status_code == 200
    assert "text/csv" in report_res.headers.get("content-type", "")
    print(f"   Tab 4 KPIV Report exported ({len(report_res.content)} bytes)")

    # ─────────────────────────────────────────────────────────────────────────
    # 2. ID Admin Flow with TOTP MFA
    # ─────────────────────────────────────────────────────────────────────────
    print("\n--- 2. Testing ID Admin Portal (admin@tuke.sk) ---")
    s_admin = MaisSession()
    login_adm = s_admin.post(f"{BASE_URL}/api/iam/auth/login", json={
        "identifier": "admin@tuke.sk",
        "password": "Mais@2026"
    })
    assert login_adm.status_code == 200, f"Admin login failed: {login_adm.text}"
    adm_login_data = login_adm.json()
    if adm_login_data.get("mfa_required"):
        otp_adm = get_totp("JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP")
        mfa_adm_res = s_admin.post(f"{BASE_URL}/api/iam/auth/mfa/verify", json={
            "mfa_challenge_token": adm_login_data["mfa_challenge_token"],
            "totp_code": otp_adm
        })
        assert mfa_adm_res.status_code == 200, f"Admin MFA verify failed: {mfa_adm_res.text}"
        adm_data = mfa_adm_res.json()
    else:
        adm_data = adm_login_data
    assert adm_data["role"] == "ID_ADMIN"
    print(f"2. Admin logged in successfully: {adm_data['user']['full_name']} ({adm_data['role']})")

    # Tab 1: User Directory & Bulk Onboard
    users_res = s_admin.get(f"{BASE_URL}/api/iam/users")
    assert users_res.status_code == 200
    users_list = users_res.json().get("items", users_res.json().get("users", []))
    print(f"   Tab 1 User Directory count: {len(users_list)}")
    assert len(users_list) > 0, "Users directory should not be empty"

    # Bulk KPIV Onboard simulation
    csv_content = io.StringIO()
    writer = csv.writer(csv_content)
    writer.writerow(["institutional_id", "full_name", "email", "department_code", "program_code", "batch_year", "temp_password"])
    writer.writerow(["23INF999", "Test Student 999", "test999@student.tuke.sk", "KPI", "BSC-KPI", 2023, "Mais@2026"])
    csv_file = io.BytesIO(csv_content.getvalue().encode("utf-8"))

    bulk_res = s_admin.post(
        f"{BASE_URL}/api/iam/users/bulk-onboard",
        files={"file": ("onboard.csv", csv_file, "text/csv")}
    )
    assert bulk_res.status_code == 200, f"Bulk onboard failed: {bulk_res.status_code} {bulk_res.text}"
    bulk_json = bulk_res.json()
    c_count = bulk_json.get("created", bulk_json.get("created_count", 0))
    s_count = bulk_json.get("skipped", bulk_json.get("skipped_count", 0))
    print(f"   Bulk onboard executed: created={c_count}, skipped={s_count}")

    # Tab 2: Role & Scopes Matrix
    scopes_res = s_admin.get(f"{BASE_URL}/api/iam/users/1/scopes")
    assert scopes_res.status_code == 200
    print(f"   Tab 2 Scopes fetched for User 1: {len(scopes_res.json().get('scopes', []))}")

    # Tab 3: Active Sessions & Tamper-Evident Hash Chain
    sess_res = s_admin.get(f"{BASE_URL}/api/iam/sessions")
    assert sess_res.status_code == 200
    sessions_active = sess_res.json().get("sessions", [])
    print(f"   Tab 3 Active Sessions: {len(sessions_active)}")
    assert len(sessions_active) > 0

    # Verify Hash Chain
    verify_res = s_admin.get(f"{BASE_URL}/api/iam/audit-logs/verify")
    assert verify_res.status_code == 200
    v_report = verify_res.json()
    print(f"   Audit Chain Status: {v_report.get('status')} ({v_report.get('checked_rows')} rows verified)")
    assert v_report.get("status") == "VALID"

    # Tab 4: System Health & Live WAL Backup
    health_res = s_admin.get(f"{BASE_URL}/api/iam/system/health")
    assert health_res.status_code == 200
    h_data = health_res.json()
    print(f"   Tab 4 Modules: {list(h_data.get('modules', {}).keys())}")
    print(f"   Database Journal Mode: {h_data.get('database', {}).get('journal_mode')}")

    # Execute Live WAL Backup
    backup_res = s_admin.post(f"{BASE_URL}/api/iam/system/backup")
    assert backup_res.status_code == 200
    b_data = backup_res.json()
    print(f"   Live WAL Backup Created: {b_data.get('backup_file')} ({b_data.get('size_bytes')} bytes)")

    # ─────────────────────────────────────────────────────────────────────────
    # 3. Floating AI Assistant Widget Flow (Deep Links & Session Memory Purge)
    # ─────────────────────────────────────────────────────────────────────────
    print("\n--- 3. Testing AI Assistant Widget (Aarav & Priya Ephemeral Memory) ---")
    s_aarav = MaisSession()
    s_aarav.post(f"{BASE_URL}/api/iam/auth/login", json={
        "identifier": "martin.horvath@student.tuke.sk",
        "password": "Mais@2026"
    })

    chat_res = s_aarav.post(f"{BASE_URL}/api/ai-bot/chat", json={
        "message": "Where do I pay my fees?"
    })
    assert chat_res.status_code == 200, f"AI chat failed: {chat_res.text}"
    chat_data = chat_res.json()
    print(f"   AI reply to Aarav: {chat_data.get('reply')[:80]}...")
    links = chat_data.get("links", [])
    print(f"   AI returned links: {[l.get('path') for l in links]}")
    assert any("/student/fees" in l.get("path", "") for l in links), "Must provide /student/fees deep link"

    # Verify history is retained for Aarav's session
    hist_aarav = s_aarav.get(f"{BASE_URL}/api/ai-bot/history").json()
    assert len(hist_aarav.get("messages", [])) > 0, "Aarav must have in-memory chat turns"
    print(f"   Aarav in-memory turns: {len(hist_aarav.get('messages', []))}")

    # Logout Aarav -> triggers session purge hook
    s_aarav.post(f"{BASE_URL}/api/iam/auth/logout")

    # Login as Priya in same or new session
    s_priya = MaisSession()
    s_priya.post(f"{BASE_URL}/api/iam/auth/login", json={
        "identifier": "elena.tothova@student.tuke.sk",
        "password": "Mais@2026"
    })

    hist_priya = s_priya.get(f"{BASE_URL}/api/ai-bot/history").json()
    print(f"   Priya fresh in-memory turns: {len(hist_priya.get('messages', []))}")
    assert len(hist_priya.get("messages", [])) == 0, "Priya must start with an empty history"

    print("\n=== ALL STEP 9 ACCEPTANCE CRITERIA VERIFIED AND PASSED! ===")

if __name__ == "__main__":
    run_tests()
