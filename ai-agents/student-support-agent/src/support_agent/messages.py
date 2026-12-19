"""Provider-neutral message and response types shared across the agent.

Conversation history is a list of plain dictionaries in one of these shapes:

    {"role": "user", "content": "When is my exam?"}
    {"role": "assistant", "content": "text or None", "tool_calls": [ToolCall dicts]}
    {"role": "tool", "tool_call_id": "call_1", "name": "check_timetable", "content": "<json>"}

Every LLM client converts this shape to its provider's own format.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "arguments": dict(self.arguments)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ToolCall:
        return cls(id=data["id"], name=data["name"], arguments=dict(data.get("arguments") or {}))


@dataclass
class LLMResponse:
    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"
    usage: dict[str, int] = field(default_factory=dict)
    response_id: str | None = None  # the provider's id for this response (Nexus: "id")
    model: str | None = None  # the model that actually answered, as the provider reports it


def user_message(text: str) -> dict[str, Any]:
    return {"role": "user", "content": text}


def assistant_message(response: LLMResponse) -> dict[str, Any]:
    message: dict[str, Any] = {"role": "assistant", "content": response.text}
    if response.tool_calls:
        message["tool_calls"] = [call.to_dict() for call in response.tool_calls]
    return message


def tool_message(tool_call_id: str, name: str, content: str) -> dict[str, Any]:
    return {"role": "tool", "tool_call_id": tool_call_id, "name": name, "content": content}
