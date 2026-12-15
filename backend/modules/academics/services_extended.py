"""
backend/modules/academics/services_extended.py
Extended university domain services for Academics:
- Course Catalog & Degree Audit / Curriculum Tracker
- Waitlist management with auto-promotion
- Learning Materials with scheduled release_at
- RFC 5545 iCalendar (.ics) Timetable Export
- Rotating QR code attendance check-in
- TA Subpermission Delegations & Subgroup sections
- Academic Calendar Events & Room Facilities
"""
import os
import json
import uuid
import hashlib
from datetime import datetime, date, timedelta
from typing import List, Dict, Any, Optional

from core.database import db
from core.audit import record_audit
from modules.academics.models import (
    Course, CourseAllocation, Enrollment, TimetableSlot, AttendanceRecord,
    StudentProfile, LecturerProfile, Program, Semester, Department,
    CourseCorequisite, CurriculumVersion, Room, WaitlistEntry,
    CourseSubgroup, TADelegation, LearningMaterial, AttendanceQRToken,
    AcademicCalendarEvent
)
from modules.finance.models import StudentHold
from modules.iam.models import User


class CatalogDegreeAuditService:

    @staticmethod
    def search_catalog(query: str = "", department_id: Optional[int] = None, language: Optional[str] = None, credits: Optional[int] = None) -> List[dict]:
        q = Course.query.filter_by(is_archived=False)
        if department_id:
            q = q.filter_by(department_id=department_id)
        if credits:
            q = q.filter_by(credits=credits)
        if query:
            q = q.filter((Course.code.ilike(f"%{query}%")) | (Course.title.ilike(f"%{query}%")))

        courses = q.order_by(Course.code.asc()).all()
        results = []
        for c in courses:
            coreqs = CourseCorequisite.query.filter_by(course_id=c.id).all()
            results.append({
                "id": c.id,
                "code": c.code,
                "title": c.title,
                "credits": c.credits,
                "course_type": c.course_type,
                "department_id": c.department_id,
                "department_code": c.department.code if c.department else None,
                "department_name": c.department.name if c.department else None,
                "prerequisite_code": c.prerequisite.code if c.prerequisite else None,
                "corequisite_codes": [cr.corequisite.code for cr in coreqs if cr.corequisite],
                "syllabus_url": c.syllabus_url,
                "capacity": c.capacity,
            })
        return results

    @staticmethod
    def get_curriculum(program_id: int) -> List[dict]:
        versions = CurriculumVersion.query.filter_by(program_id=program_id).order_by(CurriculumVersion.academic_year.desc()).all()
        return [v.to_dict() for v in versions]

    @staticmethod
    def get_degree_audit(student_id: int) -> dict:
        student = StudentProfile.query.get(student_id)
        if not student:
            raise ValueError("Student profile not found.")

        # Completed or currently enrolled courses
        enrollments = Enrollment.query.filter(
            Enrollment.student_id == student.id,
            Enrollment.status.in_(["ENROLLED", "COMPLETED"])
        ).all()

        core_earned = 0
        elective_earned = 0
        thesis_earned = 0

        for e in enrollments:
            course = e.allocation.course
            if not course:
                continue
            ctype = course.course_type
            if ctype == "CORE":
                core_earned += course.credits
            elif ctype == "ELECTIVE":
                elective_earned += course.credits
            elif ctype == "THESIS":
                thesis_earned += course.credits
            else:
                core_earned += course.credits

        # Requirements from CurriculumVersion
        curricula = CurriculumVersion.query.filter_by(program_id=student.program_id).all()
        reqs = {
            "CORE": {"required": 120, "earned": core_earned},
            "ELECTIVE": {"required": 30, "earned": elective_earned},
            "THESIS": {"required": 30, "earned": thesis_earned},
        }

        for c in curricula:
            cat = c.category.upper()
            if cat in reqs:
                reqs[cat]["required"] = c.min_credits

        total_earned = core_earned + elective_earned + thesis_earned
        total_required = sum(r["required"] for r in reqs.values())

        return {
            "student_id": student.id,
            "roll_number": student.roll_number,
            "program_name": student.program.name if student.program else None,
            "batch_year": student.batch_year,
            "categories": reqs,
            "total_earned_credits": total_earned,
            "total_required_credits": total_required,
            "progress_percent": round((total_earned / total_required) * 100.0, 1) if total_required > 0 else 0.0,
            "is_on_track": total_earned >= (student.current_semester * 30 * 0.8),
        }


class WaitlistService:

    @staticmethod
    def join_waitlist(student_id: int, allocation_id: int) -> dict:
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Course allocation not found.")

        # Check existing enrollment
        existing = Enrollment.query.filter_by(allocation_id=allocation_id, student_id=student_id).first()
        if existing and existing.status == "ENROLLED":
            raise ValueError("Student is already enrolled in this course allocation.")

        wl_existing = WaitlistEntry.query.filter_by(allocation_id=allocation_id, student_id=student_id).first()
        if wl_existing and wl_existing.status == "WAITING":
            return {"status": "ALREADY_WAITLISTED", "position": wl_existing.position}

        count = WaitlistEntry.query.filter_by(allocation_id=allocation_id, status="WAITING").count()
        new_pos = count + 1
        entry = WaitlistEntry(
            allocation_id=allocation_id,
            student_id=student_id,
            position=new_pos,
            status="WAITING"
        )
        db.session.add(entry)
        db.session.commit()
        record_audit("WAITLIST_JOINED", "WAITLIST_ENTRY", entry.id, after_state={"position": new_pos, "allocation_id": allocation_id})
        return {"status": "WAITLISTED", "position": new_pos, "entry_id": entry.id}

    @staticmethod
    def get_student_waitlist(student_id: int) -> List[dict]:
        entries = WaitlistEntry.query.filter_by(student_id=student_id, status="WAITING").all()
        return [e.to_dict() for e in entries]

    @staticmethod
    def promote_next_student(allocation_id: int) -> Optional[dict]:
        next_entry = WaitlistEntry.query.filter_by(
            allocation_id=allocation_id,
            status="WAITING"
        ).order_by(WaitlistEntry.position.asc()).first()

        if not next_entry:
            return None

        next_entry.status = "PROMOTED"
        next_entry.promoted_at = datetime.utcnow()

        # Enroll student
        enr = Enrollment(student_id=next_entry.student_id, allocation_id=allocation_id, status="ENROLLED")
        db.session.add(enr)

        # Re-index remaining waitlist entries
        remaining = WaitlistEntry.query.filter_by(allocation_id=allocation_id, status="WAITING").order_by(WaitlistEntry.position.asc()).all()
        for idx, item in enumerate(remaining, start=1):
            item.position = idx

        db.session.commit()
        record_audit("WAITLIST_PROMOTED", "ENROLLMENT", enr.id, after_state={"student_id": next_entry.student_id, "allocation_id": allocation_id})
        return next_entry.to_dict()


class MaterialsService:

    @staticmethod
    def list_materials_for_student(student_id: int, allocation_id: int) -> List[dict]:
        # Enforce that student is enrolled
        enr = Enrollment.query.filter_by(student_id=student_id, allocation_id=allocation_id, status="ENROLLED").first()
        if not enr:
            raise PermissionError("You are not enrolled in this course allocation.")

        now = datetime.utcnow()
        materials = LearningMaterial.query.filter(
            LearningMaterial.allocation_id == allocation_id,
            (LearningMaterial.release_at == None) | (LearningMaterial.release_at <= now)
        ).order_by(LearningMaterial.week_number.asc(), LearningMaterial.id.asc()).all()
        return [m.to_dict() for m in materials]

    @staticmethod
    def list_materials_for_lecturer(allocation_id: int) -> List[dict]:
        materials = LearningMaterial.query.filter_by(allocation_id=allocation_id).order_by(LearningMaterial.week_number.asc()).all()
        return [m.to_dict() for m in materials]

    @staticmethod
    def create_material(allocation_id: int, data: dict, lecturer_id: int) -> dict:
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Allocation not found.")

        rel_at = None
        if data.get("release_at"):
            rel_at = datetime.fromisoformat(data["release_at"].replace("Z", ""))

        mat = LearningMaterial(
            allocation_id=allocation_id,
            week_number=int(data.get("week_number", 1)),
            topic=data.get("topic", "General"),
            title=data["title"],
            file_url=data["file_url"],
            version=int(data.get("version", 1)),
            release_at=rel_at,
        )
        db.session.add(mat)
        db.session.commit()
        record_audit("LEARNING_MATERIAL_CREATED", "LEARNING_MATERIAL", mat.id, after_state=mat.to_dict(), actor_user_id=lecturer_id)
        return mat.to_dict()


class TimetableExportService:

    @staticmethod
    def generate_ics(user_id: int) -> str:
        """
        Generates RFC 5545 compliant iCalendar string for the student's weekly timetable.
        """
        student = StudentProfile.query.filter_by(user_id=user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        enrollments = Enrollment.query.filter_by(student_id=student.id, status="ENROLLED").all()
        alloc_ids = [e.allocation_id for e in enrollments]

        slots = TimetableSlot.query.filter(TimetableSlot.allocation_id.in_(alloc_ids)).all() if alloc_ids else []

        day_map = {"MON": "MO", "TUE": "TU", "WED": "WE", "THU": "TH", "FRI": "FR"}

        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//TUKE MAIS//Academic Calendar//EN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
            "X-WR-CALNAME:TUKE MAIS Timetable",
            "X-WR-TIMEZONE:Europe/Bratislava",
        ]

        now_str = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")

        # Base semester start: 2026-09-21 (Monday)
        base_monday = date(2026, 9, 21)
        day_offset = {"MON": 0, "TUE": 1, "WED": 2, "THU": 3, "FRI": 4}

        for s in slots:
            c = s.allocation.course if s.allocation else None
            title = f"{c.code} {c.title}" if c else "Lecture"
            location = s.room or "TUKE Campus"
            offset = day_offset.get(s.day_of_week, 0)
            slot_date = base_monday + timedelta(days=offset)

            shour, smin = [int(p) for p in s.start_time.split(":")]
            ehour, emin = [int(p) for p in s.end_time.split(":")]

            dt_start = datetime(slot_date.year, slot_date.month, slot_date.day, shour, smin).strftime("%Y%m%dT%H%M%S")
            dt_end = datetime(slot_date.year, slot_date.month, slot_date.day, ehour, emin).strftime("%Y%m%dT%H%M%S")

            uid = f"slot-{s.id}-{offset}@tuke.sk"
            rrule_day = day_map.get(s.day_of_week, "MO")

            lines.extend([
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{now_str}",
                f"DTSTART;TZID=Europe/Bratislava:{dt_start}",
                f"DTEND;TZID=Europe/Bratislava:{dt_end}",
                f"RRULE:FREQ=WEEKLY;UNTIL=20261220T235959Z;BYDAY={rrule_day}",
                f"SUMMARY:{title}",
                f"LOCATION:{location}",
                f"DESCRIPTION:Course: {title} | Room: {location} | Section: {s.slot_type}",
                "STATUS:CONFIRMED",
                "END:VEVENT",
            ])

        lines.append("END:VCALENDAR")
        return "\r\n".join(lines)


class QRAttendanceService:

    @staticmethod
    def generate_token(allocation_id: int, lecturer_id: int) -> dict:
        alloc = CourseAllocation.query.get(allocation_id)
        if not alloc:
            raise ValueError("Allocation not found.")

        # Invalidate old tokens for this allocation
        AttendanceQRToken.query.filter_by(allocation_id=allocation_id).delete()

        # Token valid for 2 minutes
        expires_at = datetime.utcnow() + timedelta(seconds=120)
        raw = f"{allocation_id}-{lecturer_id}-{uuid.uuid4().hex}"
        token_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16].upper()

        tok = AttendanceQRToken(
            allocation_id=allocation_id,
            token_hash=token_hash,
            expires_at=expires_at,
            created_by=lecturer_id
        )
        db.session.add(tok)
        db.session.commit()
        return {
            "allocation_id": allocation_id,
            "qr_token": token_hash,
            "expires_at": expires_at.isoformat(),
            "valid_seconds": 120,
        }

    @staticmethod
    def checkin(student_user_id: int, allocation_id: int, qr_token: str) -> dict:
        student = StudentProfile.query.filter_by(user_id=student_user_id).first()
        if not student:
            raise ValueError("Student profile not found.")

        # Check enrollment
        enr = Enrollment.query.filter_by(allocation_id=allocation_id, student_id=student.id, status="ENROLLED").first()
        if not enr:
            raise PermissionError("You are not enrolled in this course allocation.")

        # Validate token
        tok = AttendanceQRToken.query.filter_by(allocation_id=allocation_id, token_hash=qr_token.strip().upper()).first()
        if not tok:
            raise ValueError("Invalid QR check-in token.")

        if tok.expires_at < datetime.utcnow():
            raise ValueError("QR check-in token has expired.")

        today = date.today()
        existing = AttendanceRecord.query.filter_by(
            allocation_id=allocation_id,
            student_id=student.id,
            session_date=today,
            hour_slot=1
        ).first()

        if existing:
            existing.status = "PRESENT"
            existing.marked_at = datetime.utcnow()
        else:
            rec = AttendanceRecord(
                allocation_id=allocation_id,
                student_id=student.id,
                session_date=today,
                hour_slot=1,
                status="PRESENT",
                marked_by=tok.created_by,
                marked_at=datetime.utcnow()
            )
            db.session.add(rec)

        db.session.commit()
        record_audit("QR_ATTENDANCE_CHECKIN", "ATTENDANCE_RECORD", student.id, after_state={"allocation_id": allocation_id, "status": "PRESENT"})
        return {"status": "SUCCESS", "message": "Attendance marked PRESENT via QR check-in."}


class TADelegationService:

    @staticmethod
    def delegate(allocation_id: int, ta_user_id: int, permissions: list, granted_by: int) -> dict:
        # Strictly forbid GRADE_PUBLISH or final grades
        forbidden = {"GRADE_PUBLISH", "FINAL_GRADE_LOCK", "PUBLISH_RESULTS"}
        if any(p.upper() in forbidden for p in permissions):
            raise PermissionError("TAs cannot be delegated final grade publish or lock authority.")

        existing = TADelegation.query.filter_by(allocation_id=allocation_id, ta_user_id=ta_user_id).first()
        if existing:
            existing.permissions_json = json.dumps(permissions)
            del_rec = existing
        else:
            del_rec = TADelegation(
                allocation_id=allocation_id,
                ta_user_id=ta_user_id,
                permissions_json=json.dumps(permissions),
                granted_by=granted_by
            )
            db.session.add(del_rec)

        db.session.commit()
        record_audit("TA_DELEGATION_UPDATED", "TA_DELEGATION", del_rec.id, after_state={"permissions": permissions}, actor_user_id=granted_by)
        return del_rec.to_dict()

    @staticmethod
    def list_delegations(allocation_id: int) -> List[dict]:
        dels = TADelegation.query.filter_by(allocation_id=allocation_id).all()
        return [d.to_dict() for d in dels]


class SubgroupsCalendarService:

    @staticmethod
    def list_subgroups(allocation_id: int) -> List[dict]:
        subs = CourseSubgroup.query.filter_by(allocation_id=allocation_id).all()
        return [s.to_dict() for s in subs]

    @staticmethod
    def create_subgroup(allocation_id: int, data: dict) -> dict:
        sub = CourseSubgroup(
            allocation_id=allocation_id,
            name=data["name"],
            subgroup_type=data.get("subgroup_type", "LAB"),
            capacity=int(data.get("capacity", 25)),
            room_id=data.get("room_id"),
        )
        db.session.add(sub)
        db.session.commit()
        return sub.to_dict()

    @staticmethod
    def list_calendar(semester_id: Optional[int] = None) -> List[dict]:
        q = AcademicCalendarEvent.query
        if semester_id:
            q = q.filter_by(semester_id=semester_id)
        events = q.order_by(AcademicCalendarEvent.start_date.asc()).all()
        return [e.to_dict() for e in events]

    @staticmethod
    def create_calendar_event(data: dict) -> dict:
        evt = AcademicCalendarEvent(
            semester_id=data["semester_id"],
            title=data["title"],
            event_type=data["event_type"],
            start_date=date.fromisoformat(data["start_date"]),
            end_date=date.fromisoformat(data["end_date"]),
            description=data.get("description"),
        )
        db.session.add(evt)
        db.session.commit()
        return evt.to_dict()

    @staticmethod
    def list_rooms() -> List[dict]:
        rooms = Room.query.filter_by(is_active=True).all()
        return [r.to_dict() for r in rooms]

    @staticmethod
    def create_room(data: dict) -> dict:
        room = Room(
            building=data["building"],
            room_code=data["room_code"],
            seating_capacity=int(data.get("seating_capacity", 30)),
            equipment_specs_json=json.dumps(data.get("equipment_specs", {})),
            is_active=True
        )
        db.session.add(room)
        db.session.commit()
        return room.to_dict()
