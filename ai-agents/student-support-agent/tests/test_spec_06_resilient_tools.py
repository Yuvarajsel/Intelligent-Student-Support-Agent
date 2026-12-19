"""SPEC-06: validation, timeouts, retries with backoff, and safe failures."""

from __future__ import annotations

import time

import pytest
from helpers import RAVI, tool_messages, tool_payload

from support_agent.llm.scripted import reply, tool_calls
from support_agent.messages import ToolCall
from support_agent.tools.errors import TransientToolError
from support_agent.tools.executor import ToolExecutor
from support_agent.tools.registry import Tool, ToolRegistry


def make_registry(handler, parameters=None) -> ToolRegistry:  # type: ignore[no-untyped-def]
    registry = ToolRegistry()
    registry.register(Tool(
        "lookup", "Test tool.",
        parameters or {"type": "object", "properties": {}},
        handler,
    ))
    return registry


class Sleeps:
    def __init__(self) -> None:
        self.calls: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": ["academic", "admin"]},
        "count": {"type": "integer", "minimum": 1, "maximum": 5},
        "note": {"type": "string"},
    },
    "required": ["category"],
}


@pytest.mark.parametrize("arguments,field", [
    ({}, "category"),
    ({"category": "sports"}, "category"),
    ({"category": 3}, "category"),
    ({"category": "admin", "count": "two"}, "count"),
    ({"category": "admin", "count": 9}, "count"),
    ({"category": "admin", "count": True}, "count"),
])
def test_invalid_arguments_are_rejected_before_the_tool_runs(
    tool_context, arguments, field
) -> None:
    calls = []
    registry = make_registry(lambda ctx, args: calls.append(args) or {}, SCHEMA)

    result = ToolExecutor(registry).execute(ToolCall("c1", "lookup", arguments), tool_context())

    assert result.ok is False
    assert result.error["code"] == "INVALID_ARGUMENTS"
    assert field in result.error["message"]
    assert calls == []


def test_valid_arguments_pass_validation(tool_context) -> None:
    registry = make_registry(lambda ctx, args: {"echo": args}, SCHEMA)
    result = ToolExecutor(registry).execute(
        ToolCall("c1", "lookup", {"category": "admin", "count": 2, "note": "x"}), tool_context()
    )
    assert result.ok and result.data == {"echo": {"category": "admin", "count": 2, "note": "x"}}


def test_transient_failures_are_retried_with_backoff(tool_context) -> None:
    attempts = []

    def flaky(ctx, args):  # type: ignore[no-untyped-def]
        attempts.append(1)
        if len(attempts) < 3:
            raise TransientToolError("upstream busy")
        return {"value": 42}

    sleeps = Sleeps()
    result = ToolExecutor(make_registry(flaky), sleep=sleeps).execute(
        ToolCall("c1", "lookup", {}), tool_context()
    )

    assert result.ok and result.data == {"value": 42}
    assert result.attempts == 3
    assert sleeps.calls == [0.5, 1.0]
    assert [e["type"] for e in result.events] == ["retry", "retry"]


def test_slow_tools_time_out_and_give_up_after_the_retry_budget(tool_context) -> None:
    def slow(ctx, args):  # type: ignore[no-untyped-def]
        time.sleep(0.3)
        return {"late": True}

    sleeps = Sleeps()
    started = time.perf_counter()
    result = ToolExecutor(make_registry(slow), timeout_s=0.05, sleep=sleeps).execute(
        ToolCall("c1", "lookup", {}), tool_context()
    )
    elapsed = time.perf_counter() - started

    assert result.ok is False
    assert result.error["code"] == "TOOL_UNAVAILABLE"
    assert result.error["retryable"] is False
    assert result.attempts == 3
    assert sleeps.calls == [0.5, 1.0]
    assert elapsed < 0.6
    assert "fallback" in result.error


def test_permanent_errors_are_not_retried(tool_context) -> None:
    from support_agent.tools.errors import NotFound

    def missing(ctx, args):  # type: ignore[no-untyped-def]
        raise NotFound("no such course")

    sleeps = Sleeps()
    result = ToolExecutor(make_registry(missing), sleep=sleeps).execute(
        ToolCall("c1", "lookup", {}), tool_context()
    )
    assert result.error["code"] == "NOT_FOUND"
    assert result.attempts == 1 and sleeps.calls == []


def test_unexpected_exceptions_become_internal_errors_without_details(tool_context) -> None:
    def broken(ctx, args):  # type: ignore[no-untyped-def]
        raise ValueError("database password is hunter2")

    result = ToolExecutor(make_registry(broken)).execute(
        ToolCall("c1", "lookup", {}), tool_context()
    )

    assert result.ok is False
    assert result.error["code"] == "INTERNAL_ERROR"
    assert result.attempts == 1
    assert "hunter2" not in result.content()
    assert any(e["type"] == "exception" and e["exception"] == "ValueError"
               for e in result.events)


def test_agent_survives_a_failing_tool_and_records_attempts(make_app, settings, tmp_path) -> None:
    from dataclasses import replace

    app, llm = make_app([
        tool_calls(("check_timetable", {})),
        reply("The timetable system is down. I've noted it; please try again later."),
    ])
    from support_agent.app import build_app

    app = build_app(
        replace(settings, faults="check_timetable:timeout"),
        llm=llm, memory=app.memory, retriever=app.retriever, log_dir=tmp_path / "logs",
        executor_options={"sleep": lambda s: None},
    )
    session = app.agent.new_session(RAVI)

    result = app.agent.run_turn(session, "When is my exam?")

    assert result.status == "answered"
    error = tool_payload(tool_messages(session.history)[0])["error"]
    assert error["code"] == "TOOL_UNAVAILABLE"
    tool_event = [e for e in app.tracer.records[-1]["events"] if e["type"] == "tool_call"][0]
    assert tool_event["attempts"] == 3
