"""Constants and helpers shared by the tests."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

TODAY = date(2026, 12, 7)
RAVI = "BIT2023CS045"  # CSE, attendance 71% in one course, lab record pending
PRIYA = "BIT2023EC012"  # ECE, Rs. 12,500 fees outstanding
ARJUN = "BIT2024ME020"  # MECH, attendance 61% in one course
DIVYA = "BIT2022IT007"  # IT, everything clear


def tool_payload(message: dict[str, Any]) -> dict[str, Any]:
    """Decode the JSON content of a tool message."""
    assert message["role"] == "tool", message
    return json.loads(message["content"])


def tool_messages(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [m for m in history if m["role"] == "tool"]


def assert_history_is_well_formed(history: list[dict[str, Any]]) -> None:
    """Every tool call has exactly one result, placed after it, before the next turn."""
    open_ids: list[str] = []
    for message in history:
        if message["role"] == "assistant":
            assert not open_ids, f"tool calls left unanswered: {open_ids}"
            open_ids = [c["id"] for c in message.get("tool_calls", [])]
        elif message["role"] == "tool":
            assert message["tool_call_id"] in open_ids, (
                f"tool result {message['tool_call_id']} does not answer an open call {open_ids}"
            )
            open_ids.remove(message["tool_call_id"])
        elif message["role"] == "user":
            assert not open_ids, f"user message before tool results for {open_ids}"
