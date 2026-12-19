"""The agent's tools. Each handler receives a ToolContext and the model's arguments."""

from __future__ import annotations

from datetime import date
from typing import Any

from support_agent.guardrails.access import resolve_student_id
from support_agent.tools.errors import InvalidArguments, NotFound
from support_agent.tools.registry import Tool, ToolContext, ToolRegistry
from support_agent.workflows.eligibility import check_exam_eligibility

_STUDENT_ID_PARAM = {
    "type": "string",
    "description": "Student ID. Defaults to the signed-in student.",
}


def _student(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    student_id = resolve_student_id(ctx, args.get("student_id"))
    student = ctx.campus.get_student(student_id)
    if student is None:
        raise NotFound(f"No student record for {student_id}")
    return student


def search_policy(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query", "")).strip()
    if not query:
        raise InvalidArguments("query must not be empty")
    top_k = int(args.get("top_k", 3))
    results = [r.to_dict() for r in ctx.retriever.search(query, top_k=top_k)]
    return {"query": query, "found": bool(results), "results": results}


def get_student_profile(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    student = _student(ctx, args)
    return {
        "student_id": student["student_id"],
        "name": student["name"],
        "department": student["department"],
        "year": student["year"],
        "semester": student["semester"],
        "email": student["email"],
        "phone": student["phone"],
        "courses": [
            {"course_code": code, "course": ctx.campus.course_name(code)}
            for code in student["attendance"]
        ],
    }


def check_fee_status(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    student = _student(ctx, args)
    fees = student["fees"]
    return {
        "student_id": student["student_id"],
        "name": student["name"],
        "outstanding": fees["outstanding"],
        "currency": fees["currency"],
        "last_payment": fees["last_payment"],
        "clearance_certificate": fees["clearance_certificate"],
        "hall_ticket_blocked": fees["outstanding"] > 0,
    }


def check_timetable(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    student = _student(ctx, args)
    codes = list(student["attendance"])
    course_code = args.get("course_code")
    if course_code:
        if course_code not in codes:
            raise NotFound(f"{course_code} is not one of this student's courses")
        codes = [course_code]
    return {"student_id": student["student_id"], "exams": ctx.campus.exams_for(codes)}


def check_lab_records(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    student = _student(ctx, args)
    records = []
    for record in student["lab_records"]:
        practical = ctx.campus.exam_date(record["course_code"], "practical")
        records.append({
            **record,
            "course": ctx.campus.course_name(record["course_code"]),
            "complete": record["submitted"]
            and record["signed_experiments"] == record["total_experiments"],
            "practical_exam_date": practical.isoformat() if practical else None,
        })
    return {"student_id": student["student_id"], "lab_records": records}


def exam_eligibility(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    student_id = resolve_student_id(ctx, args.get("student_id"))
    return check_exam_eligibility(ctx, student_id)


def list_my_tickets(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    return {"tickets": ctx.memory.tickets_for(ctx.student_id)}


def create_ticket(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    ticket = ctx.memory.create_ticket(
        ctx.student_id,
        category=args["category"],
        department=args["department"],
        summary=args["summary"],
    )
    return {"ticket": ticket}


def request_leave(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    try:
        start = date.fromisoformat(args["from_date"])
        end = date.fromisoformat(args["to_date"])
    except ValueError as exc:
        raise InvalidArguments("Dates must use YYYY-MM-DD") from exc
    if end < start:
        raise InvalidArguments("to_date must not be before from_date")
    if start < ctx.today:
        raise InvalidArguments("Leave cannot start in the past")
    request = ctx.memory.create_leave_request(
        ctx.student_id, start.isoformat(), end.isoformat(), args["reason"]
    )
    approver = "class advisor" if (end - start).days < 3 else "Head of Department"
    return {"leave_request": request, "approver": approver}


def request_bonafide_certificate(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    ticket = ctx.memory.create_ticket(
        ctx.student_id,
        category="admin",
        department="Office of Student Affairs",
        summary=f"Bonafide certificate: {args['purpose']}",
    )
    return {"ticket": ticket, "expected_in_working_days": 2}


def build_registry() -> ToolRegistry:
    registry = ToolRegistry()
    student_only = {"type": "object", "properties": {"student_id": _STUDENT_ID_PARAM}}
    registry.register(Tool(
        "search_policy",
        "Search BIT academic regulations, lab rules, fee policy and campus FAQs. "
        "Returns passages with citation ids.",
        {"type": "object", "properties": {
            "query": {"type": "string", "description": "What to look up."},
            "top_k": {"type": "integer", "minimum": 1, "maximum": 5},
        }, "required": ["query"]},
        search_policy,
    ))
    registry.register(Tool(
        "get_student_profile", "The student's department, year, courses and contact details.",
        student_only, get_student_profile,
    ))
    registry.register(Tool(
        "check_fee_status", "Outstanding fees and fee clearance status.",
        student_only, check_fee_status,
    ))
    registry.register(Tool(
        "check_timetable", "End-semester exam dates, sessions and venues for the student.",
        {"type": "object", "properties": {
            "student_id": _STUDENT_ID_PARAM,
            "course_code": {"type": "string", "description": "Limit to one course."},
        }},
        check_timetable,
    ))
    registry.register(Tool(
        "check_lab_records", "Lab record submission and signature status.",
        student_only, check_lab_records,
    ))
    registry.register(Tool(
        "check_exam_eligibility",
        "Check attendance, fees and lab records against the exam eligibility rules.",
        student_only, exam_eligibility,
    ))
    registry.register(Tool(
        "list_my_tickets", "The student's support tickets and their status.",
        {"type": "object", "properties": {}}, list_my_tickets,
    ))
    registry.register(Tool(
        "create_ticket", "Raise a support ticket with a department. Needs the student's approval.",
        {"type": "object", "properties": {
            "category": {"type": "string", "enum": ["academic", "admin", "it"]},
            "summary": {"type": "string", "description": "One or two sentences."},
            "department": {"type": "string"},
        }, "required": ["category", "summary", "department"]},
        create_ticket, requires_approval=True,
    ))
    registry.register(Tool(
        "request_leave", "Submit a leave request. Needs the student's approval.",
        {"type": "object", "properties": {
            "from_date": {"type": "string", "description": "YYYY-MM-DD"},
            "to_date": {"type": "string", "description": "YYYY-MM-DD"},
            "reason": {"type": "string"},
        }, "required": ["from_date", "to_date", "reason"]},
        request_leave, requires_approval=True,
    ))
    registry.register(Tool(
        "request_bonafide_certificate",
        "Request a bonafide certificate. Needs the student's approval.",
        {"type": "object", "properties": {"purpose": {"type": "string"}},
         "required": ["purpose"]},
        request_bonafide_certificate, requires_approval=True,
    ))
    return registry
