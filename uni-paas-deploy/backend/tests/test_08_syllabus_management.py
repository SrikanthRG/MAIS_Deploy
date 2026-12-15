"""
backend/tests/test_08_syllabus_management.py
Verification test suite for Syllabus Upload and Download:
1. GET /api/academics/syllabi/<course_id> returns 200 with valid %PDF bytes for seeded courses.
2. GET /api/academics/syllabi/99999 returns clean 404 with {"error": "SYLLABUS_NOT_FOUND"}.
3. POST /api/academics/lecturer/courses/<allocation_id>/syllabus uploads valid multipart PDF (200).
4. POST /api/academics/lecturer/courses/<allocation_id>/syllabus rejects non-PDF / missing magic bytes (400).
5. Student downloads newly uploaded syllabus successfully (200).
"""
import io
import pytest
from modules.academics.models import CourseAllocation, Course


def test_01_seeded_syllabus_download(app, student_a_client):
    """Verifies that all seeded courses have valid ReportLab %PDF syllabi available for download."""
    with app.app_context():
        c = Course.query.filter_by(code="23INF501").first()
        assert c is not None
        course_id = c.id

    res = student_a_client.get(f"/api/academics/syllabi/{course_id}")
    assert res.status_code == 200
    assert res.headers["Content-Type"] == "application/pdf"
    assert res.data.startswith(b"%PDF")
    assert f"23INF501_syllabus.pdf" in res.headers.get("Content-Disposition", "")


def test_02_syllabus_not_found(app, student_a_client):
    """Verifies that non-existent course returns clean 404 {"error": "SYLLABUS_NOT_FOUND"}."""
    res = student_a_client.get("/api/academics/syllabi/999999")
    assert res.status_code == 404
    data = res.get_json()
    assert data["error"] == "SYLLABUS_NOT_FOUND"


def test_03_lecturer_syllabus_upload_and_student_download(app, lecturer_a_client, student_a_client):
    """
    Verifies full lifecycle:
    1. Lecturer uploads valid multipart PDF to their course allocation.
    2. Upload succeeds (200) with download_url and filename.
    3. Student downloads uploaded syllabus (200) with matching %PDF bytes.
    """
    with app.app_context():
        # Doc. Novák's allocation
        alloc = CourseAllocation.query.filter_by(lecturer_id=3).first()
        assert alloc is not None
        alloc_id = alloc.id
        course_id = alloc.course_id

    # Create dummy valid PDF content
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
    data = {
        "file": (io.BytesIO(pdf_bytes), "sample_curriculum.pdf", "application/pdf")
    }

    # Upload via lecturer client
    res_upload = lecturer_a_client.post(
        f"/api/academics/lecturer/courses/{alloc_id}/syllabus",
        data=data,
        content_type="multipart/form-data"
    )
    assert res_upload.status_code == 200
    up_data = res_upload.get_json()
    assert up_data["message"] == "Syllabus uploaded"
    assert up_data["course_id"] == course_id
    assert "download_url" in up_data
    assert "filename" in up_data

    # Student downloads the updated syllabus
    res_down = student_a_client.get(f"/api/academics/syllabi/{course_id}")
    assert res_down.status_code == 200
    assert res_down.headers["Content-Type"] == "application/pdf"
    assert res_down.data.startswith(b"%PDF")
    assert res_down.data == pdf_bytes


def test_04_invalid_file_upload_rejected(app, lecturer_a_client):
    """Verifies that non-PDF files or files lacking %PDF magic bytes are rejected with 400."""
    with app.app_context():
        alloc = CourseAllocation.query.filter_by(lecturer_id=3).first()
        alloc_id = alloc.id

    # 1. Non-PDF extension
    txt_data = {
        "file": (io.BytesIO(b"Hello world"), "syllabus.txt", "text/plain")
    }
    res_txt = lecturer_a_client.post(
        f"/api/academics/lecturer/courses/{alloc_id}/syllabus",
        data=txt_data,
        content_type="multipart/form-data"
    )
    assert res_txt.status_code == 400
    assert res_txt.get_json()["error"] == "INVALID_FILE"

    # 2. PDF extension but corrupted magic bytes
    fake_pdf = {
        "file": (io.BytesIO(b"NOT_A_REAL_PDF_HEADER"), "syllabus.pdf", "application/pdf")
    }
    res_fake = lecturer_a_client.post(
        f"/api/academics/lecturer/courses/{alloc_id}/syllabus",
        data=fake_pdf,
        content_type="multipart/form-data"
    )
    assert res_fake.status_code == 400
    assert res_fake.get_json()["error"] == "INVALID_FILE"
