"""
backend/modules/exams/services.py
Pure Business Logic for Module 3: Examinations.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Component weight validation (100% sum rule)
• Draft-to-Locked mark entry & immutability guards
• Mark unlock exceptions & moderation workflows
• Results publication & autonomous 10-point SGPA/CGPA engine
• Hall Ticket Attendance-and-Fee eligibility gate
• Institutional CSV report exports via Pandas
• Public accreditation & direct degree verification lookup
"""
import uuid
import math
import logging
from datetime import datetime, date
from typing import Optional, Tuple
import pandas as pd
from sqlalchemy import func, or_, and_

from core.database import db
from core.audit import record_audit
from core.security import sanitize_csv_rows
from modules.exams.models import (
    ExamSchedule, AssessmentComponent, StudentMark, SemesterResult, VerificationRequest
)
from modules.academics.models import (
    CourseAllocation, Course, Semester, StudentProfile, Enrollment, AttendanceRecord
)
from modules.finance.models import FeeLedger
from modules.iam.models import User

logger = logging.getLogger("exams.services")

ATTENDANCE_THRESHOLD = 75.0


class ExamAssessmentService:
    """Lecturer assessment component management & draft mark entry."""

    @staticmethod
    def get_components_for_allocation(allocation_id: int) -> dict:
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Allocation not found.")

        components = AssessmentComponent.query.filter_by(allocation_id=allocation_id).all()
        total_weight = sum(c.weight_percent for c in components)
        weight_valid = abs(total_weight - 100.0) < 0.01

        return {
            "allocation_id": allocation_id,
            "components": [c.to_dict() for c in components],
            "total_weight_percent": round(total_weight, 2),
            "weight_valid": weight_valid,
        }

    @staticmethod
    def save_or_update_components(allocation_id: int, components_data: list, actor_user_id: int) -> dict:
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Allocation not found.")

        saved_components = []
        for c_data in components_data:
            comp_id = c_data.get("id")
            if comp_id:
                comp = AssessmentComponent.query.get(comp_id)
                if not comp or comp.allocation_id != allocation_id:
                    continue
                if "title" in c_data and c_data["title"]:
                    comp.title = c_data["title"]
                if "component_type" in c_data and c_data["component_type"]:
                    comp.component_type = c_data["component_type"]
                if "weight_percent" in c_data and c_data["weight_percent"] is not None:
                    comp.weight_percent = float(c_data["weight_percent"])
                if "max_score" in c_data and c_data["max_score"] is not None:
                    comp.max_score = float(c_data["max_score"])
            else:
                comp = AssessmentComponent(
                    allocation_id=allocation_id,
                    title=c_data["title"],
                    component_type=c_data["component_type"],
                    weight_percent=float(c_data["weight_percent"]),
                    max_score=float(c_data["max_score"]),
                )
                db.session.add(comp)
            saved_components.append(comp)

        db.session.flush()
        all_comps = AssessmentComponent.query.filter_by(allocation_id=allocation_id).all()
        total_weight = sum(c.weight_percent for c in all_comps)
        weight_valid = abs(total_weight - 100.0) < 0.01

        record_audit(
            action_type="ASSESSMENT_COMPONENTS_UPDATED",
            target_entity="COURSE_ALLOCATION",
            target_entity_id=allocation_id,
            after_state={"total_weight": total_weight, "components_count": len(all_comps)},
            actor_user_id=actor_user_id,
        )
        db.session.commit()

        return {
            "allocation_id": allocation_id,
            "components": [c.to_dict() for c in all_comps],
            "total_weight_percent": round(total_weight, 2),
            "weight_valid": weight_valid,
        }

    @staticmethod
    def get_marks_roster(allocation_id: int) -> dict:
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Allocation not found.")

        components = AssessmentComponent.query.filter_by(allocation_id=allocation_id).all()
        comp_dict = {c.id: c for c in components}

        enrollments = Enrollment.query.filter_by(allocation_id=allocation_id, status="ENROLLED").all()
        students = []
        for e in enrollments:
            stu = e.student
            if not stu:
                continue

            marks = StudentMark.query.filter(
                StudentMark.student_id == stu.id,
                StudentMark.component_id.in_(comp_dict.keys())
            ).all() if comp_dict else []

            marks_by_comp = {m.component_id: m for m in marks}
            student_components = []
            weighted_total = 0.0

            for comp in components:
                m = marks_by_comp.get(comp.id)
                if m:
                    eff_score = m.moderated_score if m.moderated_score is not None else m.raw_score
                    component_weighted = (eff_score / comp.max_score) * comp.weight_percent if comp.max_score > 0 else 0.0
                    weighted_total += component_weighted
                    student_components.append({
                        "component_id": comp.id,
                        "component_title": comp.title,
                        "component_type": comp.component_type,
                        "raw_score": m.raw_score,
                        "moderated_score": m.moderated_score,
                        "effective_score": eff_score,
                        "max_score": comp.max_score,
                        "weight_percent": comp.weight_percent,
                        "state": m.state,
                        "entered_by": m.entered_by,
                        "locked_at": m.locked_at.isoformat() if m.locked_at else None,
                    })
                else:
                    student_components.append({
                        "component_id": comp.id,
                        "component_title": comp.title,
                        "component_type": comp.component_type,
                        "raw_score": None,
                        "moderated_score": None,
                        "effective_score": None,
                        "max_score": comp.max_score,
                        "weight_percent": comp.weight_percent,
                        "state": "NOT_ENTERED",
                        "entered_by": None,
                        "locked_at": None,
                    })

            students.append({
                "student_id": stu.id,
                "roll_number": stu.roll_number,
                "name": stu.user.full_name if stu.user else "N/A",
                "components": student_components,
                "preview_total": round(weighted_total, 2),
            })

        return {
            "allocation_id": allocation_id,
            "components": [c.to_dict() for c in components],
            "roster": students,
        }

    @staticmethod
    def save_draft_marks(allocation_id: int, component_id: int, entries: list, actor_user_id: int) -> dict:
        comp = AssessmentComponent.query.get(component_id)
        if not comp or comp.allocation_id != allocation_id:
            raise ValueError("Component does not belong to target allocation.")

        # Immutability Guard: verify none of the target rows are already locked/moderated/published
        student_ids = [e["student_id"] for e in entries]
        existing_marks = StudentMark.query.filter(
            StudentMark.component_id == component_id,
            StudentMark.student_id.in_(student_ids)
        ).all()

        for m in existing_marks:
            if m.state in ("LOCKED", "MODERATED", "PUBLISHED"):
                raise PermissionError("MARKS_LOCKED")

        # Validate score bounds
        for e in entries:
            score = float(e["raw_score"])
            if score < 0.0 or score > comp.max_score:
                raise ValueError(f"Score {score} exceeds allowed range [0.0, {comp.max_score}].")

        # Upsert
        mark_map = {m.student_id: m for m in existing_marks}
        for e in entries:
            stu_id = e["student_id"]
            score = float(e["raw_score"])
            if stu_id in mark_map:
                m = mark_map[stu_id]
                m.raw_score = score
                m.state = "DRAFT"
                m.entered_by = actor_user_id
            else:
                m = StudentMark(
                    component_id=component_id,
                    student_id=stu_id,
                    raw_score=score,
                    state="DRAFT",
                    entered_by=actor_user_id,
                )
                db.session.add(m)

        record_audit(
            action_type="MARKS_DRAFT_SAVED",
            target_entity="ASSESSMENT_COMPONENT",
            target_entity_id=component_id,
            after_state={"entries_count": len(entries)},
            actor_user_id=actor_user_id,
        )
        db.session.commit()
        return {"status": "DRAFT_SAVED", "count": len(entries)}

    @staticmethod
    def lock_marks(allocation_id: int, actor_user_id: int) -> dict:
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Allocation not found.")

        components = AssessmentComponent.query.filter_by(allocation_id=allocation_id).all()
        total_weight = sum(c.weight_percent for c in components)
        if abs(total_weight - 100.0) >= 0.01:
            raise ValueError("WEIGHT_SUM_NOT_100")

        comp_ids = [c.id for c in components]
        marks = StudentMark.query.filter(
            StudentMark.component_id.in_(comp_ids),
            StudentMark.state == "DRAFT"
        ).all()

        now = datetime.utcnow()
        for m in marks:
            m.state = "LOCKED"
            m.locked_at = now

        record_audit(
            action_type="MARKS_FINAL_LOCKED",
            target_entity="COURSE_ALLOCATION",
            target_entity_id=allocation_id,
            after_state={"locked_count": len(marks)},
            actor_user_id=actor_user_id,
        )
        db.session.commit()
        return {"status": "LOCKED", "locked_count": len(marks)}


class ExamScheduleService:
    """Autonomous exam timetable scheduling and room conflict detection."""

    @staticmethod
    def list_schedules(allocation_id: Optional[int] = None, semester_id: Optional[int] = None) -> list[dict]:
        query = ExamSchedule.query
        if allocation_id:
            query = query.filter_by(allocation_id=allocation_id)

        schedules = query.all()
        results = []
        for s in schedules:
            d = s.to_dict()
            alloc = CourseAllocation.query.get(s.allocation_id)
            if alloc and alloc.course:
                d["course_code"] = alloc.course.code
                d["course_title"] = alloc.course.title
                d["semester_id"] = alloc.semester_id
            if semester_id and d.get("semester_id") != semester_id:
                continue
            results.append(d)
        return results

    @staticmethod
    def create_schedule(data: dict, actor_user_id: int) -> dict:
        alloc = CourseAllocation.query.get(data["allocation_id"])
        if not alloc:
            raise ValueError("Course allocation not found.")

        exam_date_val = datetime.strptime(data["exam_date"], "%Y-%m-%d").date()
        start_t = data["start_time"]
        end_t = data["end_time"]
        room = data["room"].strip()

        # Overlap conflict detection: existing.start < new.end and existing.end > new.start
        conflicts = ExamSchedule.query.filter(
            ExamSchedule.exam_date == exam_date_val,
            ExamSchedule.room == room,
            ExamSchedule.start_time < end_t,
            ExamSchedule.end_time > start_t,
        ).all()

        if conflicts:
            conf = conflicts[0]
            raise ValueError(f"EXAM_ROOM_CONFLICT: Room '{room}' already occupied on {data['exam_date']} ({conf.start_time}-{conf.end_time}).")

        room_obj = None
        room_id = data.get("room_id")
        if room_id:
            from modules.academics.models import Room
            room_obj = Room.query.get(room_id)
        elif room:
            from modules.academics.models import Room
            room_obj = Room.query.filter((Room.room_code == room) | (Room.room_number == room)).first()
        if room_obj and not room_id:
            room_id = room_obj.id

        sched = ExamSchedule(
            allocation_id=data["allocation_id"],
            exam_date=exam_date_val,
            start_time=start_t,
            end_time=end_t,
            room=room,
            room_id=room_id,
            exam_type=data.get("exam_type", "END_SEMESTER"),
        )
        db.session.add(sched)
        db.session.flush()

        record_audit(
            action_type="EXAM_SCHEDULE_CREATED",
            target_entity="EXAM_SCHEDULE",
            target_entity_id=sched.id,
            after_state=sched.to_dict(),
            actor_user_id=actor_user_id,
        )
        db.session.commit()
        return sched.to_dict()

    @staticmethod
    def delete_schedule(schedule_id: int, actor_user_id: int) -> dict:
        sched = ExamSchedule.query.get(schedule_id)
        if not sched:
            raise ValueError("Schedule not found.")

        before = sched.to_dict()
        db.session.delete(sched)
        record_audit(
            action_type="EXAM_SCHEDULE_DELETED",
            target_entity="EXAM_SCHEDULE",
            target_entity_id=schedule_id,
            before_state=before,
            actor_user_id=actor_user_id,
        )
        db.session.commit()
        return {"status": "DELETED", "id": schedule_id}


class ExamModerationService:
    """Academic Office Exception Unlocking & Mark Moderation."""

    @staticmethod
    def unlock_marks(allocation_id: int, component_id: Optional[int], reason: str, actor_user_id: int) -> dict:
        if not reason or len(reason.strip()) < 3:
            raise ValueError("Reason must be at least 3 non-whitespace characters.")

        query = StudentMark.query.join(AssessmentComponent).filter(
            AssessmentComponent.allocation_id == allocation_id
        )
        if component_id:
            query = query.filter(StudentMark.component_id == component_id)

        marks = query.all()
        # Verify not already PUBLISHED
        for m in marks:
            if m.state == "PUBLISHED":
                raise ValueError("ALREADY_PUBLISHED")

        unlocked_count = 0
        for m in marks:
            if m.state in ("LOCKED", "MODERATED"):
                m.state = "DRAFT"
                m.locked_at = None
                unlocked_count += 1

        record_audit(
            action_type="MARKS_UNLOCKED_EXCEPTION",
            target_entity="COURSE_ALLOCATION",
            target_entity_id=allocation_id,
            reason=reason.strip(),
            before_state={"state": "LOCKED"},
            after_state={"state": "DRAFT", "unlocked_count": unlocked_count},
            actor_user_id=actor_user_id,
        )
        db.session.commit()
        return {"status": "UNLOCKED", "unlocked_count": unlocked_count}

    @staticmethod
    def moderate_mark(mark_id: int, moderated_score: float, reason: str, actor_user_id: int) -> dict:
        if not reason or len(reason.strip()) < 3:
            raise ValueError("Reason must be at least 3 non-whitespace characters.")

        mark = StudentMark.query.get(mark_id)
        if not mark:
            raise ValueError("Student mark not found.")

        # Academic Office moderation board can adjust marks at any stage
        # if mark.state == "PUBLISHED":
        #     raise ValueError("ALREADY_PUBLISHED")

        if moderated_score < 0.0 or moderated_score > mark.component.max_score:
            raise ValueError(f"Moderated score must be between 0.0 and {mark.component.max_score}.")

        before_state = {
            "raw_score": mark.raw_score,
            "moderated_score": mark.moderated_score,
            "state": mark.state,
        }

        mark.moderated_score = moderated_score
        mark.state = "MODERATED"
        mark.moderated_by = actor_user_id

        after_state = {
            "raw_score": mark.raw_score,
            "moderated_score": mark.moderated_score,
            "state": mark.state,
        }

        record_audit(
            action_type="MARKS_MODERATED",
            target_entity="STUDENT_MARK",
            target_entity_id=mark.id,
            reason=reason.strip(),
            before_state=before_state,
            after_state=after_state,
            actor_user_id=actor_user_id,
        )
        db.session.commit()
        return mark.to_dict()


class ExamResultService:
    """Autonomous 10-point SGPA/CGPA engine and official result publication."""

    GRADE_SCALE = [
        (90.0, "O",  10.0),
        (80.0, "A+",  9.0),
        (70.0, "A",   8.0),
        (60.0, "B+",  7.0),
        (50.0, "B",   6.0),
        (0.0,  "RA",  0.0),
    ]

    @classmethod
    def get_grade(cls, total_score: float) -> Tuple[str, float]:
        for threshold, letter, point in cls.GRADE_SCALE:
            if total_score >= threshold:
                return letter, point
        return "RA", 0.0

    @classmethod
    def publish_results(cls, semester_id: int, program_id: Optional[int], actor_user_id: int) -> dict:
        semester = Semester.query.get(semester_id)
        if not semester:
            raise ValueError("Semester not found.")

        # Find allocations for this semester
        query = CourseAllocation.query.filter_by(semester_id=semester_id)
        if program_id:
            query = query.join(Course).filter(Course.program_id == program_id)
        allocations = query.all()

        if not allocations:
            raise ValueError("No course allocations found for target semester.")

        # Enforce weight check and non-draft check on allocations that have active enrollments
        alloc_ids = [a.id for a in allocations]
        active_enrollments = Enrollment.query.filter(
            Enrollment.allocation_id.in_(alloc_ids),
            Enrollment.status == "ENROLLED"
        ).all()

        enrolled_alloc_ids = list({e.allocation_id for e in active_enrollments})

        for a_id in enrolled_alloc_ids:
            comps = AssessmentComponent.query.filter_by(allocation_id=a_id).all()
            if not comps:
                continue
            comp_ids = [c.id for c in comps]
            any_marks = StudentMark.query.filter(
                StudentMark.component_id.in_(comp_ids)
            ).count()
            if not any_marks:
                continue

            tot_w = sum(c.weight_percent for c in comps)
            if abs(tot_w - 100.0) >= 0.01:
                raise ValueError(f"UNFINALIZED_MARKS: Allocation {a_id} components do not sum to 100% (currently {tot_w}%).")

            draft_count = StudentMark.query.filter(
                StudentMark.component_id.in_(comp_ids),
                StudentMark.state == "DRAFT"
            ).count()
            if draft_count > 0:
                raise ValueError(f"UNFINALIZED_MARKS: Allocation {a_id} has {draft_count} marks still in DRAFT state.")

        # Group enrollments by student
        student_enrollments = {}
        for e in active_enrollments:
            student_enrollments.setdefault(e.student_id, []).append(e)

        published_results = []
        now = datetime.utcnow()

        for stu_id, enrolls in student_enrollments.items():
            student = StudentProfile.query.get(stu_id)
            if not student:
                continue

            total_credit_points = 0.0
            total_credits_attempted = 0
            total_credits_earned = 0
            has_arrear = False

            for e in enrolls:
                alloc = e.allocation
                course = alloc.course
                comps = AssessmentComponent.query.filter_by(allocation_id=alloc.id).all()
                if not comps:
                    continue
                comp_ids = [c.id for c in comps]

                marks = StudentMark.query.filter(
                    StudentMark.student_id == stu_id,
                    StudentMark.component_id.in_(comp_ids)
                ).all()
                if not marks:
                    continue

                mark_by_comp = {m.component_id: m for m in marks}
                course_weighted_score = 0.0

                for c in comps:
                    m = mark_by_comp.get(c.id)
                    if m:
                        eff = m.moderated_score if m.moderated_score is not None else m.raw_score
                        course_weighted_score += (eff / c.max_score) * c.weight_percent if c.max_score > 0 else 0.0
                        # Transition mark to PUBLISHED
                        m.state = "PUBLISHED"

                letter, point = cls.get_grade(round(course_weighted_score, 1))
                credits = course.credits or 3
                total_credits_attempted += credits
                total_credit_points += (credits * point)

                if letter != "RA":
                    total_credits_earned += credits
                else:
                    has_arrear = True

            if total_credits_attempted == 0:
                continue

            sem_res = SemesterResult.query.filter_by(
                student_id=stu_id,
                semester_id=semester_id
            ).first()
            stu_alloc_ids = [e.allocation_id for e in enrolls]
            stu_comp_ids = [
                c.id for c in AssessmentComponent.query.filter(
                    AssessmentComponent.allocation_id.in_(stu_alloc_ids)
                ).all()
            ] if stu_alloc_ids else []
            has_pending_for_student = bool(
                stu_comp_ids and StudentMark.query.filter(
                    StudentMark.student_id == stu_id,
                    StudentMark.component_id.in_(stu_comp_ids),
                    StudentMark.state.in_(["DRAFT", "LOCKED", "MODERATED"])
                ).count() > 0
            )
            if sem_res and not has_pending_for_student:
                published_results.append(sem_res)
                continue
            sgpa = round(total_credit_points / total_credits_attempted, 2) if total_credits_attempted > 0 else 0.0
            result_status = "ARREAR" if has_arrear else "PASS"

            # Compute cumulative CGPA across all published semesters (including current)
            prior_results = SemesterResult.query.filter(
                SemesterResult.student_id == stu_id,
                SemesterResult.semester_id != semester_id,
                SemesterResult.is_published == True
            ).all()

            cum_points = total_credit_points
            cum_credits = total_credits_attempted

            for pr in prior_results:
                pr_credits = pr.total_credits_earned or 0
                if pr_credits > 0:
                    cum_points += pr.sgpa * pr_credits
                    cum_credits += pr_credits

            cgpa = round(cum_points / cum_credits, 2) if cum_credits > 0 else sgpa

            # Upsert SemesterResult
            if not sem_res:
                sem_res = SemesterResult(
                    student_id=stu_id,
                    semester_id=semester_id,
                    sgpa=sgpa,
                    cgpa=cgpa,
                    total_credits_earned=total_credits_earned,
                    result_status=result_status,
                    is_published=True,
                    published_by=actor_user_id,
                    published_at=now,
                )
                db.session.add(sem_res)
            else:
                sem_res.sgpa = sgpa
                sem_res.cgpa = cgpa
                sem_res.total_credits_earned = total_credits_earned
                sem_res.result_status = result_status
                sem_res.is_published = True
                sem_res.published_by = actor_user_id
                sem_res.published_at = now

            # Update student's cumulative CGPA in profile
            published_results.append(sem_res)

        record_audit(
            action_type="RESULTS_PUBLISHED",
            target_entity="SEMESTER",
            target_entity_id=semester_id,
            after_state={"published_count": len(published_results)},
            actor_user_id=actor_user_id,
        )
        db.session.commit()
        return {
            "status": "PUBLISHED",
            "semester_id": semester_id,
            "students_published": len(published_results),
        }

    @classmethod
    def get_transcript_data(cls, student_id: int, include_unpublished: bool = False) -> Tuple[StudentProfile, list, dict]:
        student = StudentProfile.query.get(student_id)
        if not student:
            raise ValueError("Student profile not found.")

        res_query = SemesterResult.query.filter_by(student_id=student_id)
        if not include_unpublished:
            res_query = res_query.filter_by(is_published=True)

        sem_results = res_query.order_by(SemesterResult.semester_id.asc()).all()

        formatted_results = []
        course_grades_by_sem = {}

        for r in sem_results:
            sem = Semester.query.get(r.semester_id)
            d = r.to_dict()
            d["semester_code"] = sem.code if sem else f"Semester {r.semester_id}"
            formatted_results.append(d)

            # Get courses enrolled in that semester
            enrollments = Enrollment.query.join(CourseAllocation).filter(
                Enrollment.student_id == student_id,
                CourseAllocation.semester_id == r.semester_id,
                Enrollment.status == "ENROLLED"
            ).all()

            courses_list = []
            for e in enrollments:
                alloc = e.allocation
                course = alloc.course
                comps = AssessmentComponent.query.filter_by(allocation_id=alloc.id).all()
                marks = StudentMark.query.filter(
                    StudentMark.student_id == student_id,
                    StudentMark.component_id.in_([c.id for c in comps])
                ).all()

                mark_by_comp = {m.component_id: m for m in marks}
                course_weighted_score = 0.0

                for c in comps:
                    m = mark_by_comp.get(c.id)
                    if m:
                        eff = m.moderated_score if m.moderated_score is not None else m.raw_score
                        course_weighted_score += (eff / c.max_score) * c.weight_percent if c.max_score > 0 else 0.0

                letter, point = cls.get_grade(round(course_weighted_score, 1))
                courses_list.append({
                    "code": course.code,
                    "title": course.title,
                    "credits": course.credits or 3,
                    "total_marks": round(course_weighted_score, 1),
                    "grade": letter,
                    "grade_point": point,
                    "status": "PASS" if letter != "RA" else "ARREAR",
                })
            course_grades_by_sem[r.semester_id] = courses_list

        return student, formatted_results, course_grades_by_sem


class ExamVerificationService:
    """External degree verification and institutional reporting."""

    @staticmethod
    def list_requests(status: Optional[str] = None) -> list[dict]:
        query = VerificationRequest.query
        if status:
            query = query.filter_by(status=status.upper())
        reqs = query.order_by(VerificationRequest.created_at.desc()).all()

        results = []
        for r in reqs:
            d = r.to_dict()
            stu = StudentProfile.query.get(r.student_id)
            if stu:
                d["roll_number"] = stu.roll_number
                d["student_name"] = stu.user.full_name if stu.user else "N/A"
                d["program"] = stu.program.name if stu.program else "N/A"
            results.append(d)
        return results

    @staticmethod
    def process_request(request_id: int, status: str, remarks: Optional[str], actor_user_id: int) -> dict:
        req = VerificationRequest.query.get(request_id)
        if not req:
            raise ValueError("Verification request not found.")

        req.status = status.upper()
        req.remarks = remarks
        req.verified_by = actor_user_id
        req.verified_at = datetime.utcnow()

        record_audit(
            action_type="EXTERNAL_VERIFICATION_PROCESSED",
            target_entity="VERIFICATION_REQUEST",
            target_entity_id=request_id,
            after_state={"status": req.status, "remarks": remarks},
            actor_user_id=actor_user_id,
        )
        db.session.commit()
        return req.to_dict()

    @staticmethod
    def submit_public_request(roll_number: str, requester_org: str, requester_email: str) -> dict:
        # Match by roll_number or institutional_id
        student = StudentProfile.query.filter(
            (StudentProfile.roll_number == roll_number.strip()) |
            (StudentProfile.user.has(institutional_id=roll_number.strip()))
        ).first()
        v_dict = {}
        if student:
            code = f"VER-{datetime.utcnow().year}-{uuid.uuid4().hex[:8].upper()}"
            v_req = VerificationRequest(
                verification_code=code,
                student_id=student.id,
                requester_org=requester_org.strip(),
                requester_email=requester_email.strip(),
                status="PENDING",
            )
            db.session.add(v_req)
            db.session.flush()

            record_audit(
                action_type="EXTERNAL_VERIFICATION_REQUESTED",
                target_entity="VERIFICATION_REQUEST",
                target_entity_id=v_req.id,
                after_state={"verification_code": code, "org": requester_org},
            )
            db.session.commit()
            v_dict = v_req.to_dict()

        return {
            "status": "REQUEST_ACCEPTED",
            "message": "Verification request received and queued for Controller of Examinations review.",
            "verification": v_dict,
        }

    @staticmethod
    def lookup_public_request(verification_code: str) -> dict:
        v_req = VerificationRequest.query.filter_by(verification_code=verification_code.strip()).first()
        if not v_req:
            raise ValueError("VERIFICATION_NOT_FOUND")

        record_audit(
            action_type="EXTERNAL_VERIFICATION_LOOKUP",
            target_entity="VERIFICATION_REQUEST",
            target_entity_id=v_req.id,
        )
        db.session.commit()

        if v_req.status != "VERIFIED":
            return {
                "verification_code": v_req.verification_code,
                "status": v_req.status,
                "message": "Request is pending review or rejected.",
            }

        student = StudentProfile.query.get(v_req.student_id)
        return {
            "verification_code": v_req.verification_code,
            "status": "VERIFIED",
            "student_name": student.user.full_name if (student and student.user) else "N/A",
            "program": student.program.name if (student and student.program) else "N/A",
            "batch_year": student.batch_year if student else None,
            "academic_status": student.academic_status if student else "ACTIVE",
            "cgpa": (
                SemesterResult.query.filter_by(student_id=student.id, is_published=True).order_by(SemesterResult.semester_id.desc()).first().cgpa
                if SemesterResult.query.filter_by(student_id=student.id, is_published=True).first()
                else (SemesterResult.query.filter_by(student_id=student.id).order_by(SemesterResult.semester_id.desc()).first().cgpa if SemesterResult.query.filter_by(student_id=student.id).first() else None)
            ) if student else None,
            "verified_at": v_req.verified_at.isoformat() if v_req.verified_at else None,
        }

    @staticmethod
    def export_report_csv(report_type: str, semester_id: int, actor_user_id: int) -> bytes:
        sem = Semester.query.get(semester_id)
        if not sem:
            raise ValueError("Semester not found.")

        rows = []
        if report_type == "pass_percentage":
            results = SemesterResult.query.filter_by(semester_id=semester_id).all()
            total = len(results)
            passed = sum(1 for r in results if r.result_status == "PASS")
            arrears = total - passed
            pct = round((passed / total * 100.0), 2) if total > 0 else 0.0
            rows.append({
                "Semester Code": sem.code,
                "Total Students Appeared": total,
                "Passed": passed,
                "Arrears": arrears,
                "Pass Percentage (%)": pct,
            })

        elif report_type == "defaulters":
            enrollments = Enrollment.query.join(CourseAllocation).filter(
                CourseAllocation.semester_id == semester_id,
                Enrollment.status == "ENROLLED"
            ).all()
            # Calculate attendance per student
            student_ids = list({e.student_id for e in enrollments})
            for stu_id in student_ids:
                stu = StudentProfile.query.get(stu_id)
                records = AttendanceRecord.query.filter_by(student_id=stu_id).all()
                tot = len(records)
                pres = sum(1 for r in records if r.status in ("PRESENT", "EXCUSED"))
                pct = round((pres / tot * 100.0), 1) if tot > 0 else 100.0
                if pct < ATTENDANCE_THRESHOLD:
                    rows.append({
                        "Roll Number": stu.roll_number,
                        "Name": stu.user.full_name if stu.user else "N/A",
                        "Program": stu.program.code if stu.program else "N/A",
                        "Total Sessions": tot,
                        "Attended": pres,
                        "Attendance (%)": pct,
                        "Status": "DEFAULTER",
                    })

        elif report_type == "cgpa_summary":
            results = SemesterResult.query.filter_by(semester_id=semester_id).all()
            for r in results:
                stu = StudentProfile.query.get(r.student_id)
                rows.append({
                    "Roll Number": stu.roll_number if stu else "N/A",
                    "Student Name": stu.user.full_name if (stu and stu.user) else "N/A",
                    "Program": stu.program.code if (stu and stu.program) else "N/A",
                    "SGPA": r.sgpa,
                    "Cumulative CGPA": r.cgpa,
                    "Credits Earned": r.total_credits_earned,
                    "Result Status": r.result_status,
                })

        elif report_type == "enrollment_summary":
            allocs = CourseAllocation.query.filter_by(semester_id=semester_id).all()
            for a in allocs:
                cnt = Enrollment.query.filter_by(allocation_id=a.id, status="ENROLLED").count()
                rows.append({
                    "Course Code": a.course.code if a.course else "N/A",
                    "Course Title": a.course.title if a.course else "N/A",
                    "Section": a.section,
                    "Lecturer": a.lecturer.user.full_name if (a.lecturer and a.lecturer.user) else "N/A",
                    "Enrolled Count": cnt,
                    "Course Capacity": a.course.capacity if a.course else "N/A",
                })
        else:
            raise ValueError(f"Unknown report type: {report_type}")

        rows = sanitize_csv_rows(rows)
        df = pd.DataFrame(rows)
        csv_bytes = df.to_csv(index=False).encode("utf-8")

        record_audit(
            action_type="INSTITUTIONAL_REPORT_EXPORTED",
            target_entity="REPORT",
            target_entity_id=f"{report_type}_{semester_id}",
            actor_user_id=actor_user_id,
        )
        db.session.commit()
        return csv_bytes


class StudentExamService:
    """Student exam overview and server-side hall ticket eligibility gate."""

    @staticmethod
    def evaluate_hall_ticket_eligibility(student_id: int, semester_id: Optional[int] = None) -> dict:
        student = StudentProfile.query.get(student_id)
        if not student:
            raise ValueError("Student profile not found.")

        if not semester_id:
            active_sem = Semester.query.filter_by(is_active=True).first()
            semester_id = active_sem.id if active_sem else None

        # 1. Attendance Gate: overall attendance in active semester courses
        enrollments = Enrollment.query.join(CourseAllocation).filter(
            Enrollment.student_id == student_id,
            Enrollment.status == "ENROLLED"
        )
        if semester_id:
            enrollments = enrollments.filter(CourseAllocation.semester_id == semester_id)
        enrollments = enrollments.all()

        alloc_ids = [e.allocation_id for e in enrollments]
        records = AttendanceRecord.query.filter(
            AttendanceRecord.student_id == student_id,
            AttendanceRecord.allocation_id.in_(alloc_ids)
        ).all() if alloc_ids else []

        tot_sessions = len(records)
        pres_sessions = sum(1 for r in records if r.status in ("PRESENT", "EXCUSED"))
        attendance_pct = round((pres_sessions / tot_sessions * 100.0), 1) if tot_sessions > 0 else 100.0
        attendance_ok = attendance_pct >= ATTENDANCE_THRESHOLD

        # 2. Fee Gate: zero UNPAID / PARTIAL rows in fee_ledgers for student
        fee_query = FeeLedger.query.filter_by(student_id=student_id)
        if semester_id:
            fee_query = fee_query.filter((FeeLedger.semester_id == semester_id) | (FeeLedger.status.in_(["UNPAID", "PARTIAL"])))
        fees = fee_query.all()

        unpaid_fees = [f for f in fees if f.status in ("UNPAID", "PARTIAL")]
        fees_ok = len(unpaid_fees) == 0

        blocking_reasons = []
        if not attendance_ok:
            blocking_reasons.append(
                f"Attendance ({attendance_pct}%) is below mandatory {ATTENDANCE_THRESHOLD}% threshold."
            )
        if not fees_ok:
            categories = ", ".join([f.fee_category for f in unpaid_fees])
            blocking_reasons.append(f"Outstanding fee balance for categories: {categories}.")

        eligible = attendance_ok and fees_ok

        return {
            "eligible": eligible,
            "attendance_ok": attendance_ok,
            "attendance_pct": attendance_pct,
            "fees_ok": fees_ok,
            "blocking_reasons": blocking_reasons,
        }

    @staticmethod
    def get_student_overview(user_id: int) -> dict:
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        active_sem = Semester.query.filter_by(is_active=True).first()
        active_sem_id = active_sem.id if active_sem else None

        # Live eligibility gate
        eligibility = StudentExamService.evaluate_hall_ticket_eligibility(student.id, active_sem_id)

        # Enrolled allocations
        enrollments = Enrollment.query.filter_by(student_id=student.id, status="ENROLLED").all()
        alloc_ids = [e.allocation_id for e in enrollments]

        # Upcoming exam schedules
        schedules = ExamSchedule.query.filter(
            ExamSchedule.allocation_id.in_(alloc_ids)
        ).order_by(ExamSchedule.exam_date.asc(), ExamSchedule.start_time.asc()).all() if alloc_ids else []

        sched_list = []
        for s in schedules:
            d = s.to_dict()
            alloc = CourseAllocation.query.get(s.allocation_id)
            if alloc and alloc.course:
                d["course_code"] = alloc.course.code
                d["course_title"] = alloc.course.title
            sched_list.append(d)

        # Internal assessments (INTERNAL/PRACTICAL that are LOCKED, MODERATED, or PUBLISHED)
        components = AssessmentComponent.query.filter(
            AssessmentComponent.allocation_id.in_(alloc_ids),
            AssessmentComponent.component_type.in_(("INTERNAL", "PRACTICAL"))
        ).all() if alloc_ids else []

        comp_ids = [c.id for c in components]
        marks = StudentMark.query.filter(
            StudentMark.student_id == student.id,
            StudentMark.component_id.in_(comp_ids),
            StudentMark.state.in_(("LOCKED", "MODERATED", "PUBLISHED"))
        ).all() if comp_ids else []

        marks_list = []
        for m in marks:
            alloc = CourseAllocation.query.get(m.component.allocation_id) if m.component else None
            course = alloc.course if alloc else None
            eff = m.moderated_score if m.moderated_score is not None else m.raw_score
            marks_list.append({
                "course_code": course.code if course else "—",
                "course_title": course.title if course else "—",
                "component_title": m.component.title,
                "score": eff,
                "max_score": m.component.max_score,
                "weight_percent": m.component.weight_percent,
                "state": m.state,
            })

        # Published semester results history
        results = SemesterResult.query.filter_by(
            student_id=student.id,
            is_published=True
        ).order_by(SemesterResult.semester_id.desc()).all()

        results_list = []
        for r in results:
            sem = Semester.query.get(r.semester_id)
            d = r.to_dict()
            d["semester_code"] = sem.code if sem else f"Semester {r.semester_id}"
            results_list.append(d)

        # Cumulative CGPA resolution: published results take precedence, falling back to latest recorded result
        latest_published = SemesterResult.query.filter_by(student_id=student.id, is_published=True).order_by(SemesterResult.semester_id.desc()).first()
        latest_cgpa = latest_published.cgpa if latest_published else None
        if latest_cgpa is None:
            latest_any = SemesterResult.query.filter_by(student_id=student.id).order_by(SemesterResult.semester_id.desc()).first()
            if latest_any:
                latest_cgpa = latest_any.cgpa

        return {
            "student_id": student.id,
            "roll_number": student.roll_number,
            "cgpa": latest_cgpa,
            "hall_ticket_eligibility": eligibility,
            "exam_schedules": sched_list,
            "internal_marks": marks_list,
            "published_results": results_list,
        }
