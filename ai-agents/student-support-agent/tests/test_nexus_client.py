"""The Nexus API client: request format and response parsing (no network needed)."""

from __future__ import annotations

import json

import pytest

from support_agent.llm import nexus_client
from support_agent.llm.base import LLMError
from support_agent.llm.nexus_client import NexusClient


@pytest.fixture
def nexus_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEXUS_API_KEY", "test-key")
    monkeypatch.setenv("NEXUS_MODEL", "test-model")
    monkeypatch.delenv("NEXUS_BASE_URL", raising=False)


def test_uses_the_nexus_base_url_without_v1(nexus_env) -> None:
    assert NexusClient().endpoint == "https://nexusapi.navigatelabs.ai/chat/completions"


def test_base_url_can_be_overridden(nexus_env, monkeypatch) -> None:
    monkeypatch.setenv("NEXUS_BASE_URL", "https://example.test/")
    assert NexusClient().endpoint == "https://example.test/chat/completions"


def test_missing_key_or_model_is_a_clear_error(monkeypatch) -> None:
    monkeypatch.delenv("NEXUS_API_KEY", raising=False)
    with pytest.raises(LLMError, match="NEXUS_API_KEY"):
        NexusClient(model="m")
    monkeypatch.setenv("NEXUS_API_KEY", "k")
    monkeypatch.delenv("NEXUS_MODEL", raising=False)
    with pytest.raises(LLMError, match="NEXUS_MODEL"):
        NexusClient()


def test_request_and_response_round_trip(nexus_env, monkeypatch) -> None:
    sent = {}

    def fake_post(url, payload, headers, timeout_s):  # type: ignore[no-untyped-def]
        sent.update(url=url, payload=payload, headers=headers)
        return {"choices": [{"finish_reason": "tool_calls", "message": {
            "content": None,
            "tool_calls": [{"id": "c9", "type": "function", "function": {
                "name": "check_timetable", "arguments": "{\"course_code\": \"CS3501\"}"}}],
        }}], "usage": {"total_tokens": 42}}

    monkeypatch.setattr(nexus_client, "post_json", fake_post)
    history = [
        {"role": "user", "content": "When is my exam?"},
        {"role": "assistant", "content": None,
         "tool_calls": [{"id": "c1", "name": "check_fee_status", "arguments": {}}]},
        {"role": "tool", "tool_call_id": "c1", "name": "check_fee_status", "content": "{}"},
    ]
    tools = [{"name": "check_timetable", "description": "d", "parameters": {"type": "object"}}]

    response = NexusClient().complete("system text", history, tools)

    assert sent["url"].endswith("/chat/completions")
    assert sent["headers"]["authorization"] == "Bearer test-key"
    payload = sent["payload"]
    assert payload["model"] == "test-model"
    assert payload["messages"][0] == {"role": "system", "content": "system text"}
    assert payload["messages"][2]["tool_calls"][0]["function"]["arguments"] == "{}"
    assert payload["messages"][3] == {"role": "tool", "tool_call_id": "c1", "content": "{}"}
    assert payload["tools"][0]["function"]["name"] == "check_timetable"
    assert json.dumps(payload)
    assert response.tool_calls[0].arguments == {"course_code": "CS3501"}
    assert response.usage == {"total_tokens": 42}
