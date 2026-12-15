"""
backend/modules/exams/abac.py
ABAC Predicates for Module 3: Examinations.
"""
import logging
from modules.academics.models import CourseAllocation

logger = logging.getLogger("exams.abac")


def require_allocated_lecturer(user, scopes, req, kwargs):
    """
    ABAC Predicate: Verifies that the authenticated user is the assigned LECTURER
    for the target CourseAllocation (allocation_id).
    """
    if not user or not user.role or user.role.name != "LECTURER":
        return False

    allocation_id = (
        kwargs.get("allocation_id")
        or (req.view_args.get("allocation_id") if req.view_args else None)
        or req.args.get("allocation_id")
    )
    if not allocation_id and req.is_json:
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
