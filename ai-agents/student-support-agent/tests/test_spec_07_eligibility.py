"""SPEC-07: the exam eligibility workflow."""

from __future__ import annotations

import copy
import json
from datetime import date

import pytest
from helpers import ARJUN, DIVYA, PRIYA, RAVI

from support_agent.campus_data import CampusData
from support_agent.messages import ToolCall
from support_agent.tools.executor import ToolExecutor
from support_agent.workflows.eligibility import CITATIONS, check_exam_eligibility


def run(tool_context, student_id: str, today: date | None = None) -> dict:  # type: ignore[no-untyped-def]
    ctx = tool_context(student_id)
    if today:
        ctx.today = today
    return check_exam_eligibility(ctx, student_id)


def check(result: dict, rule: str, course_code: str | None = None) -> dict:
    matches = [c for c in result["checks"]
               if c["rule"] == rule and c["course_code"] == course_code]
    assert len(matches) == 1, f"expected one {rule}/{course_code} check, got {matches}"
    return matches[0]


def test_ravi_is_conditionally_eligible(tool_context) -> None:
    result = run(tool_context, RAVI)

    assert result["student_id"] == RAVI
    assert result["as_of"] == "2026-12-07"
    assert result["overall"] == "conditional"
    assert check(result, "attendance", "CS3501")["status"] == "pass"
    condonation = check(result, "attendance", "CS3502")
    assert condonation["status"] == "condonation_required"
    assert condonation["citation"] == CITATIONS["condonation"]
    assert check(result, "fees")["status"] == "pass"
    lab = check(result, "lab_record", "CS3511")
    assert lab["status"] == "action_required"
    assert lab["citation"] == CITATIONS["lab_deadline"]
    assert result["actions"][0]["course_code"] == "CS3511"
    assert result["actions"][0]["deadline"] == "2026-12-08"
    assert any(a["course_code"] == "CS3502" and a["deadline"] is None
               for a in result["actions"])


def test_check_order_is_stable(tool_context) -> None:
    result = run(tool_context, RAVI)
    assert [(c["rule"], c["course_code"]) for c in result["checks"]] == [
        ("attendance", "CS3501"),
        ("attendance", "CS3502"),
        ("attendance", "CS3511"),
        ("fees", None),
        ("lab_record", "CS3511"),
    ]


def test_outstanding_fees_make_a_student_ineligible(tool_context) -> None:
    result = run(tool_context, PRIYA)
    assert result["overall"] == "not_eligible"
    fees = check(result, "fees")
    assert fees["status"] == "fail"
    assert "12500" in fees["detail"].replace(",", "")
    assert fees["citation"] == CITATIONS["fees"]


def test_attendance_below_the_condonation_floor_fails(tool_context) -> None:
    result = run(tool_context, ARJUN)
    assert result["overall"] == "not_eligible"
    assert check(result, "attendance", "ME2301")["status"] == "fail"
    assert check(result, "attendance", "ME2301")["citation"] == CITATIONS["condonation"]


def test_a_student_with_everything_clear_is_eligible(tool_context) -> None:
    result = run(tool_context, DIVYA)
    assert result["overall"] == "eligible"
    assert result["actions"] == []
    assert all(c["status"] == "pass" for c in result["checks"])


def test_lab_record_after_the_deadline_fails(tool_context) -> None:
    result = run(tool_context, RAVI, today=date(2026, 12, 9))
    lab = check(result, "lab_record", "CS3511")
    assert lab["status"] == "fail"
    assert lab["citation"] == CITATIONS["lab_late"]
    assert result["overall"] == "not_eligible"


def test_deadline_day_itself_still_counts_as_on_time(tool_context) -> None:
    result = run(tool_context, RAVI, today=date(2026, 12, 8))
    assert check(result, "lab_record", "CS3511")["status"] == "action_required"


@pytest.mark.parametrize("percent,status", [
    (75, "pass"), (74, "condonation_required"), (65, "condonation_required"), (64, "fail"),
])
def test_attendance_boundaries(settings, memory, retriever, percent, status) -> None:
    students = json.loads((settings.data_dir / "students.json").read_text())["students"]
    timetable = json.loads((settings.data_dir / "timetable.json").read_text())
    divya = copy.deepcopy(next(s for s in students if s["student_id"] == DIVYA))
    divya["attendance"]["IT4702"] = percent
    from support_agent.tools.registry import ToolContext

    ctx = ToolContext(DIVYA, CampusData([divya], timetable), memory, retriever, date(2026, 12, 7))
    assert check(check_exam_eligibility(ctx, DIVYA), "attendance", "IT4702")["status"] == status


def test_unsigned_experiments_mean_the_record_is_incomplete(settings, memory, retriever) -> None:
    students = json.loads((settings.data_dir / "students.json").read_text())["students"]
    timetable = json.loads((settings.data_dir / "timetable.json").read_text())
    divya = copy.deepcopy(next(s for s in students if s["student_id"] == DIVYA))
    divya["lab_records"][0].update(submitted=True, signed_experiments=8)
    from support_agent.tools.registry import ToolContext

    ctx = ToolContext(DIVYA, CampusData([divya], timetable), memory, retriever, date(2026, 12, 7))
    lab = check(check_exam_eligibility(ctx, DIVYA), "lab_record", "IT4711")
    assert lab["status"] == "action_required"
    assert "2" in lab["detail"]


def test_the_workflow_is_exposed_as_a_tool(registry, tool_context) -> None:
    result = ToolExecutor(registry).execute(
        ToolCall("c1", "check_exam_eligibility", {}), tool_context(RAVI)
    )
    assert result.ok and result.data["overall"] == "conditional"
