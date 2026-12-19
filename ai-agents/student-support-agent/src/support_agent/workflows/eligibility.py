"""Deterministic exam eligibility workflow. See SPEC-07.

This is a fixed workflow, not something the model plans: the same records must
always produce the same result.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from support_agent.tools.registry import ToolContext

MIN_ATTENDANCE = 75
CONDONATION_FLOOR = 65
LAB_RECORD_DAYS_BEFORE = 7

CITATIONS = {
    "attendance": "academic_regulations#2-attendance-requirements",
    "condonation": "academic_regulations#3-condonation-of-attendance",
    "eligibility": "academic_regulations#4-examination-eligibility",
    "fees": "fee_policy#5-hall-ticket-withholding",
    "lab_deadline": "lab_manual#2-record-submission-deadline",
    "lab_late": "lab_manual#3-late-submission",
}


def check_exam_eligibility(ctx: ToolContext, student_id: str) -> dict[str, Any]:
    raise NotImplementedError("SPEC-07: implement the exam eligibility workflow")
