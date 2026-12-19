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


def _group_units(messages: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Group each assistant tool-call message with its immediately following tool results."""
    units: list[list[dict[str, Any]]] = []
    i = 0
    while i < len(messages):
        msg = messages[i]
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            unit = [msg]
            i += 1
            while i < len(messages) and messages[i].get("role") == "tool":
                unit.append(messages[i])
                i += 1
            units.append(unit)
        else:
            units.append([msg])
            i += 1
    return units


def _summary_message(text: str) -> dict[str, Any]:
    return {"role": "user", "content": f"{SUMMARY_PREFIX}\n{text}" if text else SUMMARY_PREFIX}


def fit_history(
    history: list[dict[str, Any]],
    budget_tokens: int,
    summarizer: Summarizer = default_summarizer,
) -> list[dict[str, Any]]:
    """Return the messages to send to the model, within `budget_tokens`."""
    if not history:
        return []
    if sum(estimate_tokens(m) for m in history) <= budget_tokens:
        return list(history)

    last_user_idx = max(
        (i for i, m in enumerate(history) if m.get("role") == "user"),
        default=0,
    )
    older = history[:last_user_idx]
    current_turn = history[last_user_idx:]
    if not older:
        return list(current_turn)

    units = _group_units(older)
    current_tokens = sum(estimate_tokens(m) for m in current_turn)
    unit_tokens = [sum(estimate_tokens(m) for m in u) for u in units]

    dropped: list[dict[str, Any]] = []
    remaining_tokens = sum(unit_tokens) + current_tokens

    for idx, unit in enumerate(units):
        dropped.extend(unit)
        remaining_tokens -= unit_tokens[idx]
        summary_text = summarizer(dropped)
        summary_msg = _summary_message(summary_text)
        if estimate_tokens(summary_msg) + remaining_tokens <= budget_tokens:
            kept_older = [m for u in units[idx + 1 :] for m in u]
            return [summary_msg, *kept_older, *current_turn]

    # All older units were dropped; trim oldest summary lines until within budget.
    lines = summarizer(dropped).splitlines()
    while lines:
        summary_msg = _summary_message("\n".join(lines))
        if estimate_tokens(summary_msg) + current_tokens <= budget_tokens:
            return [summary_msg, *current_turn]
        lines.pop(0)

    empty_summary = _summary_message("")
    if estimate_tokens(empty_summary) + current_tokens <= budget_tokens:
        return [empty_summary, *current_turn]
    return list(current_turn)
