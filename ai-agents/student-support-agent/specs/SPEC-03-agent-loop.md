# SPEC-03: Agent loop drops tool calls and crashes at the step limit

| | |
|---|---|
| Type | Bug |
| Level | Hard |
| Area | Agent loop |
| Tests | `tests/test_spec_03_agent_loop.py` |
| Start in | `agent_loop/loop.py` |

## Problem

On the Nexus API, *"Am I ready for my exams?"* sometimes fails with an HTTP 400
saying a tool call has no matching tool message. Other times the
answer ignores one of the checks the model asked for.

Separately, when the model keeps calling tools, the CLI crashes with
`RuntimeError: Agent did not finish within 6 steps`.

Models can return several tool calls in one response. Read how `run_turn`
handles `response.tool_calls`, and compare the history it builds with what
`llm/nexus_client.py` sends to the API.

## Required behaviour

1. Every tool call in a model response **must** be run in the order given, and
   each result appended as a tool message with **its own** `tool_call_id`.
2. After each step, every tool call in the history has exactly one result, and
   all results come before the next model call.
3. If a call needs approval (see SPEC-04 for how approval works):
   - calls before it run normally;
   - the turn stops with status `awaiting_approval` and that call becomes the
     pending action;
   - each call after it gets a tool result with error code
     `SKIPPED_AWAITING_APPROVAL` (the model may ask again later).
4. Unknown tools are reported to the model as an error result (code
   `UNKNOWN_TOOL`), not raised.
5. When `max_steps` model calls have been made without a final answer, the turn
   **must** end with status `step_limit` and the reply `STEP_LIMIT_REPLY`. That
   reply is also added to the history as an assistant message, and the trace
   is written with that status.
6. `AgentResult.tools_used` lists every tool that actually ran, in order.

## Acceptance criteria

- All tests in `test_spec_03_agent_loop.py` pass.
- In the viva, you can explain a trace from a multi-tool turn step by step.
