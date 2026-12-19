"""SPEC-08: keep the history sent to the model within a token budget."""

from __future__ import annotations

import json

from helpers import RAVI, assert_history_is_well_formed

from support_agent.llm.scripted import reply, tool_calls
from support_agent.memory.context import SUMMARY_PREFIX, estimate_tokens, fit_history


def user(text: str) -> dict:
    return {"role": "user", "content": text}


def assistant(text: str) -> dict:
    return {"role": "assistant", "content": text}


def tool_round(call_id: str, name: str, payload: dict) -> list[dict]:
    return [
        {"role": "assistant", "content": None,
         "tool_calls": [{"id": call_id, "name": name, "arguments": {}}]},
        {"role": "tool", "tool_call_id": call_id, "name": name, "content": json.dumps(payload)},
    ]


def conversation(turns: int) -> list[dict]:
    history: list[dict] = []
    for i in range(turns):
        history.append(user(f"Question {i}: tell me about rule {i} in detail please"))
        history += tool_round(f"c{i}", "search_policy", {"results": ["x" * 200]})
        history.append(assistant(f"Answer {i}: " + "detail " * 30))
    return history


def total(messages: list[dict]) -> int:
    return sum(estimate_tokens(m) for m in messages)


def test_history_within_budget_is_returned_unchanged() -> None:
    history = conversation(2)
    assert fit_history(history, budget_tokens=10_000) == history


def test_result_fits_the_budget_and_keeps_the_latest_turn() -> None:
    history = conversation(8) + [user("Latest question about fees")]
    budget = 500

    result = fit_history(history, budget)

    assert total(result) <= budget
    assert result[-1] == user("Latest question about fees")
    assert len(result) < len(history)


def test_tool_calls_are_never_separated_from_their_results() -> None:
    history = conversation(8) + [user("Latest")]
    for budget in (250, 400, 650, 900):
        result = fit_history(history, budget)
        assert_history_is_well_formed(result)
        assert result[0]["role"] != "tool"


def test_dropped_messages_are_summarised_first() -> None:
    history = conversation(8) + [user("Latest")]

    result = fit_history(history, 600)

    assert result[0]["role"] == "user"
    assert result[0]["content"].startswith(SUMMARY_PREFIX)
    assert "Question 0" in result[0]["content"]
    kept_questions = [m["content"] for m in result[1:] if m["role"] == "user"]
    assert "Question 0: tell me about rule 0 in detail please" not in kept_questions


def test_the_newest_messages_are_kept_in_order() -> None:
    history = conversation(8) + [user("Latest")]
    result = fit_history(history, 700)
    kept = result[1:]
    assert kept == history[len(history) - len(kept):]


def test_current_turn_is_kept_even_if_it_alone_exceeds_the_budget() -> None:
    history = conversation(3) + [user("Latest")] + tool_round(
        "big", "search_policy", {"results": ["y" * 4000]}
    )
    result = fit_history(history, 300)
    assert result[-3:] == history[-3:]
    assert_history_is_well_formed(result)


def test_custom_summarizer_is_used() -> None:
    history = conversation(6) + [user("Latest")]
    result = fit_history(history, 500, summarizer=lambda dropped: f"{len(dropped)} dropped")
    assert result[0]["content"].startswith(SUMMARY_PREFIX)
    assert result[0]["content"].endswith("dropped")


def test_agent_sends_a_trimmed_history_but_keeps_the_full_one(make_app) -> None:
    script = []
    for _ in range(6):
        script += [tool_calls(("search_policy", {"query": "attendance rules"})),
                   reply("Answer " + "detail " * 40)]
    app, llm = make_app(script, context_budget=900)
    session = app.agent.new_session(RAVI)

    for i in range(6):
        app.agent.run_turn(session, f"Question {i} about attendance rules")

    last_sent = llm.calls[-1].messages
    assert last_sent[0]["content"].startswith(SUMMARY_PREFIX)
    assert_history_is_well_formed(last_sent)
    assert len(session.history) > len(last_sent)
    assert session.history[0] == {"role": "user", "content": "Question 0 about attendance rules"}
