"""A deterministic fake LLM for tests and debugging.

Give it the responses you want, in order. It records every call so tests can
inspect the system prompt, the history and the tools the agent sent.

    llm = ScriptedLLM([
        tool_calls(("check_timetable", {})),
        reply("Your first exam is on 15 December."),
    ])
"""

from __future__ import annotations

import copy
import itertools
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from support_agent.messages import LLMResponse, ToolCall

ScriptItem = LLMResponse | Callable[[str, list[dict[str, Any]], list[dict[str, Any]]], LLMResponse]

_ids = itertools.count(1)


@dataclass
class RecordedCall:
    system: str
    messages: list[dict[str, Any]]
    tool_names: list[str]


class ScriptedLLM:
    provider = "scripted"

    def __init__(self, script: list[ScriptItem]) -> None:
        self.script = list(script)
        self.calls: list[RecordedCall] = []

    def complete(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        self.calls.append(
            RecordedCall(system, copy.deepcopy(messages), [t["name"] for t in tools])
        )
        if not self.script:
            raise AssertionError("ScriptedLLM has no more scripted responses")
        item = self.script.pop(0)
        return item(system, messages, tools) if callable(item) else item


def reply(text: str) -> LLMResponse:
    return LLMResponse(text=text)


def tool_calls(*calls: tuple[str, dict[str, Any]], text: str | None = None) -> LLMResponse:
    return LLMResponse(
        text=text,
        tool_calls=[ToolCall(f"call_{next(_ids)}", name, dict(args)) for name, args in calls],
        stop_reason="tool_use",
    )
