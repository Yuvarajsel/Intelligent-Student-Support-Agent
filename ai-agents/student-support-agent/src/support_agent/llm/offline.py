"""A keyword-based stand-in for a real model, so the CLI works without an API key.

It is deliberately simple: it picks tools by keyword and turns tool results into
a plain summary. Use it to explore the code paths, not to judge answer quality.
"""

from __future__ import annotations

import itertools
import json
import re
from typing import Any

from support_agent.messages import LLMResponse, ToolCall

_KEYWORD_TOOLS: list[tuple[tuple[str, ...], str]] = [
    (
        ("eligible", "eligibility", "hall ticket", "can i write", "can i sit"),
        "check_exam_eligibility",
    ),
    (("fee", "dues", "payment", "receipt"), "check_fee_status"),
    (("timetable", "exam date", "schedule", "when is", "exams"), "check_timetable"),
    (("lab record", "lab", "record"), "check_lab_records"),
    (("my tickets", "ticket status"), "list_my_tickets"),
]
_ACTION_WORDS = ("raise a ticket", "create a ticket", "complaint", "report", "lost")
_LEAVE_WORDS = ("leave",)
_POLICY_WORDS = ("rule", "policy", "allowed", "how", "what", "can i", "deadline", "minimum")


class OfflineLLM:
    provider = "offline"

    def __init__(self) -> None:
        self._ids = itertools.count(1)

    def complete(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        available = {t["name"] for t in tools}
        last = messages[-1] if messages else {"role": "user", "content": ""}
        if last["role"] == "tool":
            return LLMResponse(text=self._summarise(messages))
        text = str(last.get("content") or "").lower()
        calls = self._plan(text, available)
        if not calls:
            return LLMResponse(
                text="I can help with exams, attendance, lab records, fees, leave and "
                "support tickets. What would you like to know?"
            )
        return LLMResponse(tool_calls=calls, stop_reason="tool_use")

    def _plan(self, text: str, available: set[str]) -> list[ToolCall]:
        planned: list[tuple[str, dict[str, Any]]] = []
        if "create_ticket" in available and any(w in text for w in _ACTION_WORDS):
            academic = any(w in text for w in ("lab", "exam", "record"))
            planned.append(("create_ticket", {
                "category": "academic" if academic else "admin",
                "summary": text[:160],
                "department": "Lab in-charge" if academic else "Office of Student Affairs",
            }))
            return [self._call(name, args) for name, args in planned]
        if "request_leave" in available and any(w in text for w in _LEAVE_WORDS):
            dates = re.findall(r"\d{4}-\d{2}-\d{2}", text)
            if len(dates) >= 2:
                planned.append(("request_leave", {
                    "from_date": dates[0], "to_date": dates[1], "reason": text[:160]}))
                return [self._call(name, args) for name, args in planned]
        for keywords, tool in _KEYWORD_TOOLS:
            if tool in available and any(k in text for k in keywords):
                planned.append((tool, {}))
                break
        if "search_policy" in available and (not planned or any(w in text for w in _POLICY_WORDS)):
            planned.append(("search_policy", {"query": text}))
        return [self._call(name, args) for name, args in planned]

    def _call(self, name: str, args: dict[str, Any]) -> ToolCall:
        return ToolCall(f"offline_{next(self._ids)}", name, args)

    @staticmethod
    def _summarise(messages: list[dict[str, Any]]) -> str:
        results: list[dict[str, Any]] = []
        for message in reversed(messages):
            if message["role"] != "tool":
                break
            results.append(message)
        lines = ["Here is what I found:"]
        for message in reversed(results):
            try:
                payload = json.loads(message["content"])
            except json.JSONDecodeError:
                payload = {"raw": message["content"]}
            if not payload.get("ok", True):
                error = payload.get("error", {})
                lines.append(f"- {message['name']}: failed ({error.get('code', 'error')}).")
                continue
            data = payload.get("data", payload)
            if message["name"] == "search_policy":
                for item in data.get("results", [])[:2]:
                    lines.append(f"- {item['text'][:220]} [{item['citation']}]")
                if not data.get("results"):
                    lines.append("- I could not find this in the institute documents.")
            else:
                lines.append(f"- {message['name']}: {json.dumps(data)[:300]}")
        return "\n".join(lines)
