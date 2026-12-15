"""
backend/tests/test_03_fault_isolation.py
Step 10: Fault-Isolation, Maintenance Mode & Ollama Outage Resilience Verification.
"""
import httpx
import pytest


def test_finance_maintenance_isolation(admin_client, student_a_client, lecturer_a_client, client):
    """
    Verify that placing the Finance module into MAINTENANCE mode:
    1. Returns 503 on finance endpoints.
    2. Keeps IAM, Academics, and Lecturer endpoints fully ONLINE (200).
    3. Rejects putting IAM itself into MAINTENANCE (400).
    4. Restores normal 200 operation once finance is switched back ONLINE.
    """
    # 1. Toggle Finance to MAINTENANCE
    toggle_on = admin_client.post("/api/iam/system/modules/finance/maintenance", json={"enabled": True})
    assert toggle_on.status_code == 200
    assert toggle_on.get_json().get("state") == "MAINTENANCE"

    # Finance endpoints fail-isolated with 503
    fin_503 = student_a_client.get("/api/finance/student/fees")
    assert fin_503.status_code == 503
    assert fin_503.get_json().get("status") == "MAINTENANCE" or "maintenance" in str(fin_503.get_json()).lower()

    # IAM login remains healthy (200)
    login_res = client.post("/api/iam/auth/login", json={
        "identifier": "martin.horvath@student.tuke.sk",
        "password": "Mais@2026",
    })
    assert login_res.status_code == 200

    # Academics student dashboard remains healthy (200)
    acad_res = student_a_client.get("/api/academics/student/dashboard")
    assert acad_res.status_code == 200

    # Lecturer courses remain healthy (200)
    lec_res = lecturer_a_client.get("/api/academics/lecturer/courses")
    assert lec_res.status_code == 200

    # 2. Rejects placing IAM into MAINTENANCE
    iam_toggle = admin_client.post("/api/iam/system/modules/iam/maintenance", json={"enabled": True})
    assert iam_toggle.status_code == 400
    assert "CANNOT_PUT_IAM_IN_MAINTENANCE" in iam_toggle.get_json().get("message", "")

    # 3. Restore Finance to ONLINE
    toggle_off = admin_client.post("/api/iam/system/modules/finance/maintenance", json={"enabled": False})
    assert toggle_off.status_code == 200
    assert toggle_off.get_json().get("state") == "ONLINE"

    fin_200 = student_a_client.get("/api/finance/student/fees")
    assert fin_200.status_code == 200


def test_ai_bot_maintenance_isolation(admin_client, student_a_client):
    """Verify that placing the AI Bot into MAINTENANCE mode returns 503 for chat while academics remain online."""
    # Put AI Bot in MAINTENANCE
    on_res = admin_client.post("/api/iam/system/modules/ai_bot/maintenance", json={"enabled": True})
    assert on_res.status_code == 200

    # AI Bot chat returns 503
    ai_503 = student_a_client.post("/api/ai-bot/chat", json={"message": "Help me navigate"})
    assert ai_503.status_code == 503

    # Academics remains online
    acad_ok = student_a_client.get("/api/academics/student/dashboard")
    assert acad_ok.status_code == 200

    # Restore AI Bot to ONLINE
    off_res = admin_client.post("/api/iam/system/modules/ai_bot/maintenance", json={"enabled": False})
    assert off_res.status_code == 200


def test_ollama_outage_resilience(monkeypatch, client, student_a_client):
    """
    Verify Ollama outage resilience:
    1. GET /health/ready returns 200 with status='READY' and ai_engine='DEGRADED'.
    2. POST /api/ai-bot/chat falls back to deterministic rule-based links with degraded=True.
    """
    def mock_httpx_raise(*args, **kwargs):
        raise httpx.ConnectError("Simulated Ollama connection failure")

    # Monkeypatch both module-level and client-level httpx
    monkeypatch.setattr(httpx, "get", mock_httpx_raise)
    monkeypatch.setattr(httpx, "post", mock_httpx_raise)
    monkeypatch.setattr(httpx.Client, "get", mock_httpx_raise)
    monkeypatch.setattr(httpx.Client, "post", mock_httpx_raise)

    # Health check remains 200 READY, reporting AI as DEGRADED
    health_res = client.get("/health/ready")
    assert health_res.status_code == 200
    h_data = health_res.get_json()
    assert h_data.get("status") == "READY"
    assert h_data.get("ai_engine") == "DEGRADED"

    # AI chat returns 200 with degraded fallback navigation
    chat_res = student_a_client.post("/api/ai-bot/chat", json={"message": "Where do I pay my fees?"})
    assert chat_res.status_code == 200
    c_data = chat_res.get_json()
    assert c_data.get("degraded") is True
    links = [l["path"] for l in c_data.get("links", [])]
    assert "/student/fees" in links
