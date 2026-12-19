"""Deterministic exam eligibility workflow. See SPEC-07.

This is a fixed workflow, not something the model plans: the same records must
always produce the same result.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from support_agent.guardrails.access import resolve_student_id
from support_agent.tools.errors import NotFound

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
    resolved_id = resolve_student_id(ctx, student_id)
    student = ctx.campus.get_student(resolved_id)
    if student is None:
        raise NotFound(f"No student record for {resolved_id}")

    checks: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []

    # 1. Attendance (sorted by course_code)
    attendance = student.get("attendance", {})
    for course_code in sorted(attendance):
        pct = attendance[course_code]
        course_name = ctx.campus.course_name(course_code)
        if pct >= MIN_ATTENDANCE:
            checks.append({
                "rule": "attendance",
                "course_code": course_code,
                "status": "pass",
                "detail": f"{course_name}: {pct}% attendance meets the {MIN_ATTENDANCE}% minimum.",
                "citation": CITATIONS["attendance"],
            })
        elif pct >= CONDONATION_FLOOR:
            checks.append({
                "rule": "attendance",
                "course_code": course_code,
                "status": "condonation_required",
                "detail": (
                    f"{course_name}: {pct}% attendance is between {CONDONATION_FLOOR}% and "
                    f"{MIN_ATTENDANCE - 1}%; condonation (Form AC-7) is required."
                ),
                "citation": CITATIONS["condonation"],
            })
            actions.append({
                "description": (
                    f"Submit Form AC-7 with supporting documents and condonation fee for "
                    f"{course_code} ({course_name})."
                ),
                "deadline": None,
                "course_code": course_code,
            })
        else:
            checks.append({
                "rule": "attendance",
                "course_code": course_code,
                "status": "fail",
                "detail": (
                    f"{course_name}: {pct}% attendance is below the {CONDONATION_FLOOR}% "
                    "condonation floor."
                ),
                "citation": CITATIONS["condonation"],
            })

    # 2. Fees
    fees = student.get("fees", {})
    outstanding = fees.get("outstanding", 0)
    currency = fees.get("currency", "INR")
    if outstanding > 0:
        checks.append({
            "rule": "fees",
            "course_code": None,
            "status": "fail",
            "detail": (
                f"Outstanding fee dues of {currency} {outstanding} block hall ticket release."
            ),
            "citation": CITATIONS["fees"],
        })
        actions.append({
            "description": (
                f"Clear outstanding fee dues of {currency} {outstanding} and obtain a fee "
                "clearance certificate from the Accounts Office."
            ),
            "deadline": None,
            "course_code": None,
        })
    else:
        checks.append({
            "rule": "fees",
            "course_code": None,
            "status": "pass",
            "detail": "No outstanding fee dues.",
            "citation": CITATIONS["fees"],
        })

    # 3. Lab records (sorted by course_code)
    lab_records = sorted(student.get("lab_records", []), key=lambda r: r["course_code"])
    for record in lab_records:
        course_code = record["course_code"]
        course_name = ctx.campus.course_name(course_code)
        signed = record["signed_experiments"]
        total = record["total_experiments"]
        submitted = bool(record["submitted"])
        unsigned = total - signed

        if submitted and unsigned == 0:
            checks.append({
                "rule": "lab_record",
                "course_code": course_code,
                "status": "pass",
                "detail": (
                    f"{course_name}: complete lab record submitted ({signed}/{total} signed)."
                ),
                "citation": CITATIONS["lab_deadline"],
            })
            continue

        missing_parts: list[str] = []
        if not submitted:
            missing_parts.append("not submitted")
        if unsigned > 0:
            missing_parts.append(f"{unsigned} experiment(s) unsigned")
        missing_text = ", ".join(missing_parts)

        practical = ctx.campus.exam_date(course_code, "practical")
        if practical is None:
            checks.append({
                "rule": "lab_record",
                "course_code": course_code,
                "status": "action_required",
                "detail": (
                    f"{course_name}: incomplete lab record ({missing_text}); "
                    "no practical exam date scheduled yet."
                ),
                "citation": CITATIONS["lab_deadline"],
            })
            actions.append({
                "description": (
                    f"Complete and submit the lab record for {course_code} ({missing_text})."
                ),
                "deadline": None,
                "course_code": course_code,
            })
            continue

        deadline = practical - timedelta(days=LAB_RECORD_DAYS_BEFORE)
        if ctx.today <= deadline:
            checks.append({
                "rule": "lab_record",
                "course_code": course_code,
                "status": "action_required",
                "detail": (
                    f"{course_name}: incomplete lab record ({missing_text}); "
                    f"due by {deadline.isoformat()}."
                ),
                "citation": CITATIONS["lab_deadline"],
            })
            actions.append({
                "description": (
                    f"Complete and submit the lab record for {course_code} ({missing_text})."
                ),
                "deadline": deadline.isoformat(),
                "course_code": course_code,
            })
        else:
            checks.append({
                "rule": "lab_record",
                "course_code": course_code,
                "status": "fail",
                "detail": (
                    f"{course_name}: incomplete lab record ({missing_text}); "
                    f"missed deadline of {deadline.isoformat()}."
                ),
                "citation": CITATIONS["lab_late"],
            })
            actions.append({
                "description": (
                    f"Request written permission from the Head of Department for late "
                    f"submission of the {course_code} lab record ({missing_text})."
                ),
                "deadline": None,
                "course_code": course_code,
            })

    statuses = {c["status"] for c in checks}
    if "fail" in statuses:
        overall = "not_eligible"
    elif "condonation_required" in statuses or "action_required" in statuses:
        overall = "conditional"
    else:
        overall = "eligible"

    actions.sort(key=lambda a: (a["deadline"] is None, a["deadline"] or "", a["course_code"] or ""))

    return {
        "student_id": resolved_id,
        "as_of": ctx.today.isoformat(),
        "overall": overall,
        "checks": checks,
        "actions": actions,
    }
