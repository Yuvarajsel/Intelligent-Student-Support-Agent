# SPEC-06: Resilient tool execution

| | |
|---|---|
| Type | Feature |
| Level | Hard |
| Area | Failure and recovery |
| Tests | `tests/test_spec_06_resilient_tools.py` |
| Start in | `tools/executor.py`, `tools/errors.py`, `tools/faults.py` |

## Problem

Campus systems are slow or down during exam season. Today a single timeout or
bug inside a tool crashes the whole conversation, and bad arguments from the
model reach the tools unchecked. Reproduce it with:

```bash
SUPPORT_AGENT_FAULTS="check_timetable:timeout" python -m support_agent chat --student BIT2023CS045
```

## Required behaviour

**Validation** (before the tool runs)

1. Check the arguments against the tool's `parameters` schema: required fields,
   `type` (`string`, `integer`, `number`, `boolean`, `array`, `object`;
   `true` is not an integer), `enum`, `minimum` and `maximum`.
2. Invalid arguments return error code `INVALID_ARGUMENTS` with a message that
   names the field. The handler is not called.

**Timeouts and retries**

3. A handler that runs longer than `timeout_s` counts as a `ToolTimeout`.
4. Errors with `retryable=True` (`TransientToolError`, `ToolTimeout`) are
   retried up to `max_retries` times. Before retry *k* (1, 2, ...), call
   `self.sleep(backoff_s[k-1])`, reusing the last value if there are more
   retries than backoff values. Record each retry in `result.events` as
   `{"type": "retry", ...}`.
5. When retries run out, return code `TOOL_UNAVAILABLE` with `retryable: false`
   and a `fallback` field telling the model what to say to the student.
6. Other `ToolError`s are returned at once with their own code (no retry).

**Unexpected exceptions**

7. Any other exception becomes code `INTERNAL_ERROR`. The exception's message
   must not reach the tool result. Add `{"type": "exception", "exception":
   "<class name>"}` to `result.events` so the trace shows what happened.

**Reporting**

8. `result.attempts` is the number of times the handler ran.
9. The agent never crashes because of a tool, and the trace's `tool_call`
   event shows the attempts.

## Acceptance criteria

- All tests in `test_spec_06_resilient_tools.py` pass.
- Using the fault injection above, the assistant tells the student the system
  is unavailable and offers a next step. Save that trace for `logs/`.
