"""
Moodle-Inspired LMS Course Space Routes.
Supports Week 1-12 curriculum accordions, learning materials, student activity completion tracking,
assignments, submissions, and sidebar widgets (announcements and upcoming events).
"""
from datetime import datetime, date, timedelta
from flask import request, jsonify, g
from core.database import db
from core.security import require_auth
from core.audit import record_audit
from modules.academics.models import (
    CourseAllocation, Course, Semester, LearningMaterial,
    StudentMaterialCompletion, StudentProfile, LecturerProfile, Notice, Enrollment
)
from modules.exams.models import Assignment, AssignmentSubmission, ExamSchedule
from modules.iam.models import User


def register_lms_routes(blueprint):

    @blueprint.get("/courses/<int:alloc_id>/lms")
    @require_auth(roles=["STUDENT", "LECTURER", "ACADEMIC_OFFICE"])
    def get_course_lms(alloc_id: int):
        alloc = CourseAllocation.query.get(alloc_id)
        if not alloc:
            return jsonify(error="NOT_FOUND", message="Course allocation not found."), 404

        if g.current_role == "LECTURER" and alloc.lecturer_id != g.current_user_id:
            return jsonify(error="FORBIDDEN", message="Unauthorized to view another lecturer's course space."), 403

        course = alloc.course
        lecturer = User.query.get(alloc.lecturer_id) if alloc.lecturer_id else None
        lect_profile = LecturerProfile.query.filter_by(user_id=alloc.lecturer_id).first() if alloc.lecturer_id else None

        # Determine current student profile if user is a student and enforce enrollment scope
        student = None
        student_completions = set()
        if g.current_role == "STUDENT":
            student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
            if not student:
                return jsonify(error="NOT_FOUND", message="Student profile not found."), 404
            enrolled = Enrollment.query.filter_by(
                student_id=student.id, allocation_id=alloc.id, status="ENROLLED"
            ).first()
            if not enrolled:
                return jsonify(error="FORBIDDEN", message="You are not enrolled in this course allocation."), 403
            comps = StudentMaterialCompletion.query.filter_by(student_id=student.id).all()
            student_completions = {c.material_id for c in comps}

        # Materials for this allocation
        materials = LearningMaterial.query.filter_by(allocation_id=alloc.id).order_by(
            LearningMaterial.week_number.asc(), LearningMaterial.id.asc()
        ).all()

        # If student, do not show hidden materials
        if g.current_role == "STUDENT":
            materials = [m for m in materials if not m.is_hidden]

        # Assignments for this allocation
        assignments = Assignment.query.filter_by(allocation_id=alloc.id).order_by(Assignment.created_at.asc()).all()

        # Student submissions map
        student_submissions = {}
        if student:
            subs = AssignmentSubmission.query.filter_by(student_id=student.id).all()
            for s in subs:
                student_submissions[s.assignment_id] = {
                    "submission_id": s.id,
                    "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
                    "grade": s.grade,
                    "feedback": s.feedback,
                    "is_late": s.is_late
                }

        # Structure into Weeks 1-12
        weeks = []
        for w in range(1, 13):
            w_materials = []
            for m in materials:
                if m.week_number == w:
                    md = m.to_dict()
                    md["completed"] = m.id in student_completions
                    w_materials.append(md)

            w_assignments = []
            for a in assignments:
                # Assign assignments to week based on id or creation
                ad = a.to_dict()
                ad["my_submission"] = student_submissions.get(a.id)
                # Map assignment to week 4, 8, 12 or by hard deadline
                w_assignments.append(ad)

            weeks.append({
                "week_number": w,
                "title": f"Week {w}: Academic Module & Practical Sessions",
                "materials": w_materials,
                "assignments": [a for a in w_assignments if ((a.get("id") % 12) + 1) == w or w in [4, 8, 12][:len(w_assignments)]]
            })

        # Calculate student overall progress
        total_materials = len(materials)
        completed_count = sum(1 for m in materials if m.id in student_completions)
        progress_pct = round((completed_count / max(total_materials, 1)) * 100, 1)

        # Announcements for course/department
        notices = Notice.query.filter(
            (Notice.department_id == course.department_id) | (Notice.department_id.is_(None))
        ).order_by(Notice.created_at.desc()).limit(5).all()

        # Upcoming exam / deadlines
        exams = ExamSchedule.query.filter_by(allocation_id=alloc.id).order_by(ExamSchedule.exam_date.asc()).all()

        return jsonify({
            "allocation": {
                "id": alloc.id,
                "section": alloc.section,
                "course_code": course.code,
                "course_title": course.title,
                "credits": course.credits,
                "term": course.term,
                "academic_year": course.academic_year,
                "syllabus_url": course.syllabus_url,
                "lecturer_name": lecturer.full_name if lecturer else None,
                "lecturer_email": lecturer.email if lecturer else None,
                "lecturer_office": lect_profile.office_room if lect_profile else "PK2-Faculty Wing",
                "lecturer_designation": lect_profile.designation if lect_profile else "Assistant Professor",
            },
            "progress": {
                "total_activities": total_materials,
                "completed_activities": completed_count,
                "percentage": progress_pct,
            },
            "weeks": weeks,
            "announcements": [n.to_dict() for n in notices],
            "upcoming_exams": [e.to_dict() for e in exams],
        }), 200

    @blueprint.post("/courses/<int:alloc_id>/materials")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def upload_course_material(alloc_id: int):
        alloc = CourseAllocation.query.get(alloc_id)
        if not alloc:
            return jsonify(error="NOT_FOUND", message="Allocation not found."), 404

        if g.current_role == "LECTURER" and alloc.lecturer_id != g.current_user_id:
            return jsonify(error="FORBIDDEN", message="Unauthorized to add materials to this course."), 403

        data = request.get_json(silent=True) or {}
        week_num = int(data.get("week_number") or 1)
        topic = (data.get("topic") or "General").strip()
        title = (data.get("title") or "Lecture Material").strip()
        file_url = (data.get("file_url") or f"/static/materials/{alloc.course.code}_w{week_num}.pdf").strip()
        material_type = (data.get("material_type") or "SLIDES").strip().upper()
        is_hidden = bool(data.get("is_hidden", False))

        mat = LearningMaterial(
            allocation_id=alloc.id,
            week_number=week_num,
            topic=topic,
            title=title,
            file_url=file_url,
            material_type=material_type,
            is_hidden=is_hidden
        )
        db.session.add(mat)
        db.session.flush()
        record_audit("MATERIAL_UPLOADED", "LEARNING_MATERIAL", mat.id, after_state=mat.to_dict(), actor_user_id=g.current_user_id)
        db.session.commit()
        return jsonify(status="CREATED", material=mat.to_dict()), 201

    @blueprint.patch("/courses/<int:alloc_id>/materials/<int:mat_id>")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def update_course_material(alloc_id: int, mat_id: int):
        alloc = CourseAllocation.query.get(alloc_id)
        if not alloc:
            return jsonify(error="NOT_FOUND", message="Allocation not found."), 404
        if g.current_role == "LECTURER" and alloc.lecturer_id != g.current_user_id:
            return jsonify(error="FORBIDDEN", message="Unauthorized to modify materials for this course."), 403

        mat = LearningMaterial.query.filter_by(id=mat_id, allocation_id=alloc_id).first()
        if not mat:
            return jsonify(error="NOT_FOUND", message="Material not found."), 404

        data = request.get_json(silent=True) or {}
        if "is_hidden" in data:
            mat.is_hidden = bool(data["is_hidden"])
        if "title" in data:
            mat.title = data["title"]
        if "topic" in data:
            mat.topic = data["topic"]

        db.session.commit()
        return jsonify(status="UPDATED", material=mat.to_dict()), 200

    @blueprint.post("/courses/<int:alloc_id>/completions")
    @require_auth(roles=["STUDENT"])
    def toggle_material_completion(alloc_id: int):
        data = request.get_json(silent=True) or {}
        material_id = data.get("material_id")
        completed = bool(data.get("completed", True))

        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404

        enrolled = Enrollment.query.filter_by(
            student_id=student.id, allocation_id=alloc_id, status="ENROLLED"
        ).first()
        if not enrolled:
            return jsonify(error="FORBIDDEN", message="You are not enrolled in this course allocation."), 403

        mat = LearningMaterial.query.filter_by(id=material_id, allocation_id=alloc_id).first()
        if not mat:
            return jsonify(error="NOT_FOUND", message="Learning material not found for this allocation."), 404

        existing = StudentMaterialCompletion.query.filter_by(
            student_id=student.id, material_id=material_id
        ).first()

        if completed and not existing:
            rec = StudentMaterialCompletion(student_id=student.id, material_id=material_id)
            db.session.add(rec)
            db.session.commit()
        elif not completed and existing:
            db.session.delete(existing)
            db.session.commit()

        return jsonify(status="SUCCESS", material_id=material_id, completed=completed), 200

    @blueprint.post("/courses/<int:alloc_id>/assignments")
    @require_auth(roles=["LECTURER", "ACADEMIC_OFFICE"])
    def create_lms_assignment(alloc_id: int):
        alloc = CourseAllocation.query.get(alloc_id)
        if not alloc:
            return jsonify(error="NOT_FOUND", message="Allocation not found."), 404

        if g.current_role == "LECTURER" and alloc.lecturer_id != g.current_user_id:
            return jsonify(error="FORBIDDEN", message="Unauthorized to create assignments for this course."), 403

        data = request.get_json(silent=True) or {}
        title = (data.get("title") or "Course Project").strip()
        description = data.get("description", "")
        max_score = float(data.get("max_score") or 100.0)
        weight_percent = float(data.get("weight_percent") or 20.0)
        deadline_str = data.get("hard_deadline") or (datetime.utcnow() + timedelta(days=14)).strftime("%Y-%m-%dT23:59:59")
        try:
            deadline_val = datetime.fromisoformat(deadline_str.replace("Z", ""))
        except Exception:
            deadline_val = datetime.utcnow() + timedelta(days=14)

        asgn = Assignment(
            allocation_id=alloc.id,
            title=title,
            description=description,
            max_score=max_score,
            weight_percent=weight_percent,
            hard_deadline=deadline_val
        )
        db.session.add(asgn)
        db.session.flush()
        record_audit("ASSIGNMENT_CREATED", "ASSIGNMENT", asgn.id, after_state=asgn.to_dict(), actor_user_id=g.current_user_id)
        db.session.commit()
        return jsonify(status="CREATED", assignment=asgn.to_dict()), 201

    @blueprint.post("/courses/<int:alloc_id>/assignments/<int:asgn_id>/submit")
    @require_auth(roles=["STUDENT"])
    def submit_lms_assignment(alloc_id: int, asgn_id: int):
        asgn = Assignment.query.filter_by(id=asgn_id, allocation_id=alloc_id).first()
        if not asgn:
            return jsonify(error="NOT_FOUND", message="Assignment not found."), 404

        student = StudentProfile.query.filter_by(user_id=g.current_user_id).first()
        if not student:
            return jsonify(error="NOT_FOUND", message="Student profile not found."), 404

        enrolled = Enrollment.query.filter_by(
            student_id=student.id, allocation_id=alloc_id, status="ENROLLED"
        ).first()
        if not enrolled:
            return jsonify(error="FORBIDDEN", message="You are not enrolled in this course allocation."), 403

        data = request.get_json(silent=True) or {}
        file_path = (data.get("file_path") or f"/uploads/submissions/student_{student.id}_asgn_{asgn.id}.zip").strip()

        is_late = datetime.utcnow() > asgn.hard_deadline if asgn.hard_deadline else False

        sub = AssignmentSubmission.query.filter_by(assignment_id=asgn.id, student_id=student.id).first()
        if not sub:
            sub = AssignmentSubmission(
                assignment_id=asgn.id,
                student_id=student.id,
                file_path=file_path,
                is_late=is_late
            )
            db.session.add(sub)
        else:
            sub.file_path = file_path
            sub.submitted_at = datetime.utcnow()
            sub.is_late = is_late

        db.session.flush()
        record_audit("ASSIGNMENT_SUBMITTED", "ASSIGNMENT_SUBMISSION", sub.id, actor_user_id=g.current_user_id)
        db.session.commit()
        return jsonify(status="SUBMITTED", submission_id=sub.id, is_late=is_late), 200
