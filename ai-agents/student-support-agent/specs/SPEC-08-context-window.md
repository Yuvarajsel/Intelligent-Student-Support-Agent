# SPEC-08: Context window management

| | |
|---|---|
| Type | Feature |
| Level | Hard |
| Area | Memory and state |
| Tests | `tests/test_spec_08_context_window.py` |
| Start in | `memory/context.py`, `agent_loop/loop.py` |

## Problem

Long conversations send the whole history to the model on every step. Cost and
latency grow with every turn, and eventually the provider rejects the request.
Cutting the oldest messages naively breaks the conversation: a tool result
without its tool call is rejected by the API.

`Agent` already calls `fit_history(history, budget)` when it has a
`context_budget`. Implement it.

## Required behaviour

1. Measure size with `estimate_tokens`. If the whole history fits
   `budget_tokens`, return it unchanged.
2. The **current turn** is everything from the last student message to the end.
   It is always kept, even if it alone is over budget.
3. Older messages are grouped into units. An assistant message with tool calls
   plus its tool results is one unit; every other message is its own unit.
   Units are never split.
4. Drop the oldest units first, just enough for the result to fit.
5. When anything is dropped, the result starts with one summary message:
   `{"role": "user", "content": SUMMARY_PREFIX + "\n" + summarizer(dropped)}`.
   It counts towards the budget. If it is still too big after every older unit
   is dropped, shorten the summary by removing its oldest lines.
6. Kept messages stay in their original order and are not modified.
7. The result never starts with a tool message and never contains an
   unanswered tool call.
8. The agent's `session.history` keeps the full conversation. Only what is sent
   to the model is trimmed.

## Acceptance criteria

- All tests in `test_spec_08_context_window.py` pass.
- `DESIGN.md` explains what the default summariser loses and how you would
  improve it with a model call.
