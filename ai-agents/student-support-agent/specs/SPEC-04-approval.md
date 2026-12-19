# SPEC-04: Approval can be misread or reused

| | |
|---|---|
| Type | Bug |
| Level | Hard |
| Area | Human-in-the-loop |
| Tests | `tests/test_spec_04_approval.py` |
| Start in | `guardrails/approval.py`, `agent_loop/loop.py`, `memory/session.py` |

## Problem

Three incidents from the pilot:

1. A student replied *"No, don't book it"* and the ticket was raised anyway.
2. After a student approved one ticket, the assistant raised a second, different
   ticket later in the conversation without asking.
3. After one student approved a ticket, another student's ticket was raised
   without asking, in a different session.

An unclear reply such as *"hmm"* also makes the assistant ask the same question
forever.

## Required behaviour

**Reading the reply** (`parse_decision`)

1. Match whole words and phrases, never parts of words: "book" is not "ok",
   "know" is not "no", "yesterday" is not "yes".
2. Any refusal signal wins over approval: *"yes... actually no"* is `deny`.
3. Return `unclear` for anything else, including an empty reply or a new question.

**Binding approval to one action**

4. Every call to a tool with `requires_approval=True` **must** be approved by
   the student, every time. An approval is used once, for the exact action
   (tool and arguments) that was shown, in that session only.
5. The action that runs is the stored one. Changing the `pending_action`
   returned in `AgentResult` must not change what runs.
6. After the action runs, is declined or is cancelled, the session has no
   pending action.

**Replies**

7. `approve`: run the stored action and continue the loop.
8. `deny`: add a tool result with error code `DECLINED_BY_STUDENT` and continue
   the loop, so the model can respond.
9. `unclear`: ask again (the reply must include "yes or no") without calling
   the model. On the third unclear reply in a row, cancel with error code
   `NO_CONFIRMATION` and continue the loop.

## Acceptance criteria

- All tests in `test_spec_04_approval.py` pass.
- `DESIGN.md` lists your approve and deny vocabulary and explains one case
  that is still ambiguous.
