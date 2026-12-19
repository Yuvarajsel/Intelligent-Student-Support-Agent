"""Keep the conversation sent to the model within a token budget. See SPEC-08."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from typing import Any

SUMMARY_PREFIX = "[Earlier conversation summary]"

Summarizer = Callable[[list[dict[str, Any]]], str]


def estimate_tokens(message: dict[str, Any]) -> int:
    """A rough, provider-neutral estimate: one token per four characters of JSON."""
    return math.ceil(len(json.dumps(message, ensure_ascii=False)) / 4)


def default_summarizer(messages: list[dict[str, Any]]) -> str:
    """Summarise dropped messages without calling a model."""
    lines: list[str] = []
    for message in messages:
        if message["role"] == "user":
            lines.append(f"- Student asked: {str(message['content'])[:120]}")
        elif message["role"] == "assistant" and message.get("tool_calls"):
            names = ", ".join(call["name"] for call in message["tool_calls"])
            lines.append(f"- Assistant used: {names}")
        elif message["role"] == "assistant" and message.get("content"):
            lines.append(f"- Assistant replied: {str(message['content'])[:120]}")
    return "\n".join(lines)


def fit_history(
    history: list[dict[str, Any]],
    budget_tokens: int,
    summarizer: Summarizer = default_summarizer,
) -> list[dict[str, Any]]:
    """Return the messages to send to the model, within `budget_tokens`."""
    raise NotImplementedError("SPEC-08: implement context window management")
