"""
backend/modules/academics/abac.py
Module-Specific Attribute-Based Access Control (ABAC) Predicates for Academics.
"""
import logging
from modules.academics.models import CourseAllocation, StudentProfile

logger = logging.getLogger("academics.abac")


def require_allocated_lecturer(user, scopes, req, kwargs):
    """
    ABAC Predicate: Verifies that the authenticated user is the assigned LECTURER
    for the target CourseAllocation (allocation_id).
    """
    if user.role.name != "LECTURER":
        return False

    allocation_id = (
        kwargs.get("allocation_id") or
        (req.view_args.get("allocation_id") if req.view_args else None) or
        req.args.get("allocation_id")
    )
    if not allocation_id:
        # Check JSON body if present
        if req.is_json:
            body = req.get_json(silent=True) or {}
            allocation_id = body.get("allocation_id")

    if not allocation_id:
        logger.warning("[abac] require_allocated_lecturer: No allocation_id found in request")
        return False

    try:
        alloc = CourseAllocation.query.get(int(allocation_id))
    except (ValueError, TypeError):
        return False

    if not alloc:
        logger.warning("[abac] require_allocated_lecturer: Allocation %s does not exist", allocation_id)
        return False

    if alloc.lecturer_id != user.id:
        logger.warning(
            "[abac] require_allocated_lecturer: User %s is not assigned lecturer for allocation %s (assigned: %s)",
            user.id, allocation_id, alloc.lecturer_id
        )
        return False

    return True


def require_mentee_advisor(user, scopes, req, kwargs):
    """
    ABAC Predicate: Verifies that the authenticated LECTURER is the assigned
    academic advisor for the target student (student_id).
    """
    if user.role.name != "LECTURER":
        return False

    student_id = (
        kwargs.get("student_id") or
        (req.view_args.get("student_id") if req.view_args else None) or
        req.args.get("student_id")
    )
    if not student_id and req.is_json:
        body = req.get_json(silent=True) or {}
        student_id = body.get("student_id")

    if not student_id:
        return False

    try:
        profile = StudentProfile.query.get(int(student_id))
    except (ValueError, TypeError):
        return False

    if not profile or profile.advisor_lecturer_id != user.id:
        logger.warning(
            "[abac] require_mentee_advisor: User %s is not advisor for student %s (assigned: %s)",
            user.id, student_id, profile.advisor_lecturer_id if profile else None
        )
        return False

    return True
