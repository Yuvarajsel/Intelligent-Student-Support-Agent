"""Classify a message before the main loop runs. See SPEC-10."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from support_agent.llm.base import LLMClient
from support_agent.prompts import Prompt

Route = Literal["academic", "admin", "escalate", "clarify"]
ROUTES: tuple[str, ...] = ("academic", "admin", "escalate", "clarify")
MIN_CONFIDENCE = 0.6

# The tools the main agent may use for each route.
ROUTE_TOOLS: dict[str, tuple[str, ...]] = {
    "academic": (
        "search_policy", "get_student_profile", "check_timetable", "check_lab_records",
        "check_exam_eligibility", "create_ticket",
    ),
    "admin": (
        "search_policy", "get_student_profile", "check_fee_status", "list_my_tickets",
        "create_ticket", "request_leave", "request_bonafide_certificate",
    ),
}

CLARIFY_REPLY = (
    "I can help with exams, attendance, lab records, fees, certificates, leave and "
    "support tickets. Could you tell me a little more about what you need?"
)
ESCALATION_REPLY = (
    "This needs a member of staff, so I've passed your request to a human advisor "
    "(reference {escalation_id}). They will contact you within one working day."
)


@dataclass
class RouteDecision:
    route: Route
    confidence: float
    reason: str
    attempts: int = 1


class Router:
    def __init__(self, llm: LLMClient, prompt: Prompt) -> None:
        self.llm = llm
        self.prompt = prompt

    def route(self, user_text: str) -> RouteDecision:
        raise NotImplementedError("SPEC-10: implement structured routing")
