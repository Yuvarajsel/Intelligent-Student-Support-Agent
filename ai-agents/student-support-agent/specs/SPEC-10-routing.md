# SPEC-10: Structured routing and escalation

| | |
|---|---|
| Type | Feature |
| Level | Medium |
| Area | Prompt engineering, routing and sub-agents |
| Tests | `tests/test_spec_10_routing.py` |
| Start in | `agent_loop/router.py`, `prompts/router_v1.md`, `agent_loop/loop.py` |

## Problem

The agent offers all ten tools on every turn, which makes wrong tool choices
more likely. It also tries to handle fee waivers and account lockouts itself,
although policy says a human must handle them. The router prompt exists, but
nothing uses it or checks its output.

## Required behaviour

**`Router.route(user_text)`**

1. Call the model with the router prompt's text as the system prompt, the
   student's message as the only message, and no tools.
2. Accept a JSON object on its own, inside a ```` ```json ```` fence, or
   surrounded by prose.
3. Validate it: `route` is one of `ROUTES`, `confidence` is a number from 0 to 1
   (not a boolean), and `reason` is a non-empty string.
4. If the output is invalid, make **one** repair call. Send the original
   message, then the invalid reply as an assistant message, then a user message
   saying the reply was invalid, why, and the expected format. `attempts` is 2.
5. If the repair also fails, return `clarify` with confidence `0.0`.
6. If confidence is below `MIN_CONFIDENCE`, the route becomes `clarify`.

**Agent integration** (`Agent(router=...)`, enabled with `--router` in the CLI)

7. Route each new student message before the main loop, except a reply to a
   pending approval. Record the decision in the trace's `route` field.
8. `academic` and `admin`: offer only the tools in `ROUTE_TOOLS[route]` for the
   whole turn, including after an approval.
9. `clarify`: reply `CLARIFY_REPLY` with status `clarify`, without calling the
   main model.
10. `escalate`: create an escalation (`memory.create_escalation`) with the
    router's reason and the student's message, reply `ESCALATION_REPLY` with its
    id, and return status `escalated` without calling the main model.
11. Clarify and escalation replies are added to the history as assistant messages.

## Acceptance criteria

- All tests in `test_spec_10_routing.py` pass.
- Version your prompt changes (`router_v2.md`, not edits to v1) and record in
  `DESIGN.md` which messages v1 misrouted and how v2 fixes them.
