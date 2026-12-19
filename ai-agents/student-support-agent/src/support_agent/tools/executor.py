"""Run tool calls and turn the outcome into a structured result. See SPEC-06."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from support_agent.messages import ToolCall
from support_agent.tools.errors import ToolError, ToolTimeout
from support_agent.tools.registry import Handler, ToolContext, ToolRegistry


@dataclass
class ToolResult:
    call_id: str
    name: str
    ok: bool
    data: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    attempts: int = 1
    latency_ms: float = 0.0
    events: list[dict[str, Any]] = field(default_factory=list)

    def content(self) -> str:
        """The JSON string sent back to the model as the tool message."""
        if self.ok:
            return json.dumps({"ok": True, "data": self.data}, ensure_ascii=False)
        return json.dumps({"ok": False, "error": self.error}, ensure_ascii=False)

    def to_trace(self) -> dict[str, Any]:
        return {
            "call_id": self.call_id,
            "tool": self.name,
            "ok": self.ok,
            "attempts": self.attempts,
            "latency_ms": round(self.latency_ms, 1),
            "data": self.data,
            "error": self.error,
            "events": self.events,
        }


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return True


def validate_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> str | None:
    """Validate arguments against a JSON Schema object. Return error message or None."""
    if not isinstance(arguments, dict):
        return "arguments must be an object"
    properties = schema.get("properties") or {}
    for field_name in schema.get("required") or ():
        if field_name not in arguments or arguments[field_name] is None:
            return f"Missing required field: {field_name}"

    for field_name, value in arguments.items():
        spec = properties.get(field_name)
        if not spec:
            continue
        expected_type = spec.get("type")
        if expected_type and not _matches_type(value, expected_type):
            return f"Field '{field_name}' must be of type {expected_type}"
        if "enum" in spec and value not in spec["enum"]:
            allowed = ", ".join(str(v) for v in spec["enum"])
            return f"Field '{field_name}' must be one of: {allowed}"
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if "minimum" in spec and value < spec["minimum"]:
                return f"Field '{field_name}' must be >= {spec['minimum']}"
            if "maximum" in spec and value > spec["maximum"]:
                return f"Field '{field_name}' must be <= {spec['maximum']}"
    return None


class ToolExecutor:
    def __init__(
        self,
        registry: ToolRegistry,
        *,
        timeout_s: float = 5.0,
        max_retries: int = 2,
        backoff_s: Sequence[float] = (0.5, 1.0),
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.registry = registry
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.backoff_s = tuple(backoff_s)
        self.sleep = sleep

    def execute(self, call: ToolCall, ctx: ToolContext) -> ToolResult:
        tool = self.registry.get(call.name)
        if tool is None:
            return ToolResult(
                call.id, call.name, ok=False, attempts=0,
                error={"code": "UNKNOWN_TOOL", "message": f"No tool named {call.name}",
                       "retryable": False},
            )

        validation_error = validate_arguments(tool.parameters, call.arguments)
        if validation_error is not None:
            return ToolResult(
                call.id, call.name, ok=False, attempts=0,
                error={"code": "INVALID_ARGUMENTS", "message": validation_error,
                       "retryable": False},
            )

        started = time.perf_counter()
        events: list[dict[str, Any]] = []
        args_copy = dict(call.arguments)
        total_attempts = max(0, self.max_retries) + 1
        last_error: ToolError | None = None

        for attempt in range(1, total_attempts + 1):
            try:
                data = self._run_with_timeout(tool.handler, ctx, args_copy, call.name)
                return ToolResult(
                    call.id, call.name, ok=True, data=data, attempts=attempt,
                    latency_ms=(time.perf_counter() - started) * 1000, events=events,
                )
            except ToolError as exc:
                if not exc.retryable:
                    return ToolResult(
                        call.id, call.name, ok=False, attempts=attempt,
                        error={"code": exc.code, "message": str(exc), "retryable": False},
                        latency_ms=(time.perf_counter() - started) * 1000, events=events,
                    )
                last_error = exc
                if attempt < total_attempts:
                    delay = self._backoff_delay(attempt)
                    events.append({
                        "type": "retry",
                        "attempt": attempt,
                        "error": exc.code,
                        "delay_s": delay,
                    })
                    self.sleep(delay)
            except Exception as exc:
                events.append({"type": "exception", "exception": type(exc).__name__})
                return ToolResult(
                    call.id, call.name, ok=False, attempts=attempt,
                    error={
                        "code": "INTERNAL_ERROR",
                        "message": "An unexpected error occurred while running the tool.",
                        "retryable": False,
                    },
                    latency_ms=(time.perf_counter() - started) * 1000, events=events,
                )

        detail = str(last_error) if last_error else f"{call.name} is temporarily unavailable"
        return ToolResult(
            call.id, call.name, ok=False, attempts=total_attempts,
            error={
                "code": "TOOL_UNAVAILABLE",
                "message": detail,
                "retryable": False,
                "fallback": (
                    f"The {call.name} service is temporarily unavailable. Tell the student "
                    "politely, suggest trying again shortly, and offer to raise a support ticket."
                ),
            },
            latency_ms=(time.perf_counter() - started) * 1000, events=events,
        )

    def _backoff_delay(self, retry_number: int) -> float:
        if not self.backoff_s:
            return 0.0
        index = min(retry_number - 1, len(self.backoff_s) - 1)
        return self.backoff_s[index]

    def _run_with_timeout(
        self, handler: Handler, ctx: ToolContext, args: dict[str, Any], tool_name: str
    ) -> dict[str, Any]:
        outcome: list[dict[str, Any]] = []
        failure: list[BaseException] = []

        def target() -> None:
            try:
                outcome.append(handler(ctx, args))
            except BaseException as exc:
                failure.append(exc)

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        thread.join(self.timeout_s)
        if thread.is_alive():
            raise ToolTimeout(f"{tool_name} exceeded timeout of {self.timeout_s}s")
        if failure:
            raise failure[0]
        return outcome[0]
