"""Nexus API client, written directly against the Chat Completions endpoint.

Configure it with environment variables (or .env):

    NEXUS_API_KEY=<your key>
    NEXUS_BASE_URL=https://nexusapi.navigatelabs.ai    # no /v1
    NEXUS_MODEL=<model name from your Nexus account>

Requests go to POST {NEXUS_BASE_URL}/chat/completions with a Bearer token.
"""

from __future__ import annotations

import json
import os
from typing import Any

from support_agent.llm.base import LLMError, post_json
from support_agent.messages import LLMResponse, ToolCall

DEFAULT_BASE_URL = "https://nexusapi.navigatelabs.ai"


class NexusClient:
    provider = "nexus"

    def __init__(
        self,
        model: str | None = None,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.2,
        timeout_s: float = 60.0,
    ) -> None:
        self.api_key = api_key or os.getenv("NEXUS_API_KEY", "")
        if not self.api_key:
            raise LLMError("Set NEXUS_API_KEY in .env to use the Nexus provider.")
        self.base_url = (base_url or os.getenv("NEXUS_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.model = model or os.getenv("NEXUS_MODEL", "")
        if not self.model:
            raise LLMError("Set NEXUS_MODEL in .env to the model name from your Nexus account.")
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout_s = timeout_s

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def build_payload(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, *to_nexus_messages(messages)],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": t["parameters"],
                    },
                }
                for t in tools
            ]
        return payload

    def complete(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        data = post_json(
            self.endpoint,
            self.build_payload(system, messages, tools),
            headers={"authorization": f"Bearer {self.api_key}"},
            timeout_s=self.timeout_s,
        )
        return parse_response(data)


def to_nexus_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert the neutral history (see messages.py) to Chat Completions messages."""
    converted: list[dict[str, Any]] = []
    for message in messages:
        role = message["role"]
        if role == "assistant" and message.get("tool_calls"):
            converted.append({
                "role": "assistant",
                "content": message.get("content"),
                "tool_calls": [
                    {
                        "id": call["id"],
                        "type": "function",
                        "function": {
                            "name": call["name"],
                            "arguments": json.dumps(call.get("arguments", {})),
                        },
                    }
                    for call in message["tool_calls"]
                ],
            })
        elif role == "tool":
            converted.append({
                "role": "tool",
                "tool_call_id": message["tool_call_id"],
                "content": message["content"],
            })
        elif role in ("user", "assistant"):
            converted.append({"role": role, "content": message.get("content") or ""})
        else:
            raise LLMError(f"Unknown message role: {role!r}")
    return converted


def parse_response(data: dict[str, Any]) -> LLMResponse:
    try:
        choice = data["choices"][0]
        message = choice["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"Unexpected Nexus response: {str(data)[:300]}") from exc
    calls = []
    for raw in message.get("tool_calls") or []:
        arguments = raw["function"].get("arguments") or "{}"
        try:
            parsed = json.loads(arguments) if isinstance(arguments, str) else dict(arguments)
        except json.JSONDecodeError:
            parsed = {"_raw": arguments}
        calls.append(ToolCall(raw["id"], raw["function"]["name"], parsed))
    return LLMResponse(
        text=message.get("content"),
        tool_calls=calls,
        stop_reason=choice.get("finish_reason") or "stop",
        usage=data.get("usage") or {},
        response_id=data.get("id"),
        model=data.get("model"),
    )
