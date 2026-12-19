"""Classify a message before the main loop runs. See SPEC-10."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Literal, cast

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

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


@dataclass
class RouteDecision:
    route: Route
    confidence: float
    reason: str
    attempts: int = 1


def _extract_json_object(raw: str) -> dict[str, Any] | None:
    """Extract the first JSON object from plain text, a code fence, or surrounding prose."""
    candidates: list[str] = []
    for match in _FENCE_RE.finditer(raw):
        candidates.append(match.group(1).strip())
    candidates.append(raw.strip())

    decoder = json.JSONDecoder()
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
        for idx, ch in enumerate(candidate):
            if ch != "{":
                continue
            try:
                parsed, _ = decoder.raw_decode(candidate, idx)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                continue
    return None


def _validate_route(raw: str) -> tuple[RouteDecision | None, str | None]:
    obj = _extract_json_object(raw)
    if obj is None:
        return None, "output did not contain a valid JSON object"

    route = obj.get("route")
    if not isinstance(route, str) or route not in ROUTES:
        return None, f"'route' must be one of {', '.join(ROUTES)}"

    confidence = obj.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        return None, "'confidence' must be a number between 0 and 1"
    if not (0.0 <= float(confidence) <= 1.0):
        return None, "'confidence' must be between 0 and 1"

    reason = obj.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        return None, "'reason' must be a non-empty string"

    final_route: Route = "clarify" if float(confidence) < MIN_CONFIDENCE else cast(Route, route)
    return RouteDecision(
        route=final_route,
        confidence=float(confidence),
        reason=reason.strip(),
        attempts=1,
    ), None


class Router:
    def __init__(self, llm: LLMClient, prompt: Prompt) -> None:
        self.llm = llm
        self.prompt = prompt

    def route(self, user_text: str) -> RouteDecision:
        messages = [{"role": "user", "content": user_text}]
        first_resp = self.llm.complete(self.prompt.template, messages, [])
        raw_first = first_resp.text or ""
        decision, error = _validate_route(raw_first)
        if decision is not None:
            return decision

        repair_prompt = (
            f"Your previous reply was invalid: {error}. "
            'Respond with only a JSON object: {"route": "<academic|admin|escalate|clarify>", '
            '"confidence": <number from 0 to 1>, "reason": "<one short sentence>"}.'
        )
        repair_messages = [
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": raw_first},
            {"role": "user", "content": repair_prompt},
        ]
        second_resp = self.llm.complete(self.prompt.template, repair_messages, [])
        raw_second = second_resp.text or ""
        decision, _ = _validate_route(raw_second)
        if decision is not None:
            decision.attempts = 2
            return decision

        return RouteDecision(
            route="clarify",
            confidence=0.0,
            reason="Router output could not be validated after repair attempt.",
            attempts=2,
        )
