"""SPEC-10: structured routing, tool scoping and escalation to a human."""

from __future__ import annotations

import pytest
from helpers import RAVI

from support_agent.agent_loop.router import (
    CLARIFY_REPLY,
    ROUTE_TOOLS,
    Router,
)
from support_agent.llm.scripted import ScriptedLLM, reply, tool_calls
from support_agent.prompts import PromptLibrary


@pytest.fixture
def router_prompt(settings):  # type: ignore[no-untyped-def]
    return PromptLibrary(settings.prompts_dir).load("router_v1")


def route_with(router_prompt, *responses: str):  # type: ignore[no-untyped-def]
    llm = ScriptedLLM([reply(r) for r in responses])
    return Router(llm, router_prompt), llm


def test_plain_json_is_parsed(router_prompt) -> None:
    router, llm = route_with(
        router_prompt, '{"route": "academic", "confidence": 0.93, "reason": "Exam date."}'
    )
    question = "When is my compiler design exam?"
    decision = router.route(question)
    assert (decision.route, decision.confidence, decision.attempts) == ("academic", 0.93, 1)
    assert llm.calls[0].tool_names == []
    assert llm.calls[0].system.startswith("You route messages")
    assert llm.calls[0].messages == [{"role": "user", "content": question}]


def test_json_inside_a_code_fence_or_prose_is_accepted(router_prompt) -> None:
    router, _ = route_with(
        router_prompt,
        'Sure!\n```json\n{"route": "admin", "confidence": 0.8, "reason": "Certificate."}\n```',
    )
    assert router.route("I need a bonafide certificate").route == "admin"


@pytest.mark.parametrize("bad", [
    "academic",
    '{"route": "sports", "confidence": 0.9, "reason": "x"}',
    '{"route": "admin", "confidence": 1.7, "reason": "x"}',
    '{"route": "admin", "confidence": "high", "reason": "x"}',
    '{"route": "admin", "reason": "x"}',
])
def test_invalid_output_gets_one_repair_attempt(router_prompt, bad) -> None:
    router, llm = route_with(
        router_prompt, bad, '{"route": "admin", "confidence": 0.9, "reason": "Fees."}'
    )
    decision = router.route("fee receipt please")
    assert decision.route == "admin" and decision.attempts == 2
    repair = llm.calls[1].messages
    assert repair[0] == {"role": "user", "content": "fee receipt please"}
    assert repair[1] == {"role": "assistant", "content": bad}
    assert repair[2]["role"] == "user" and "invalid" in repair[2]["content"].lower()


def test_two_invalid_outputs_fall_back_to_clarify(router_prompt) -> None:
    router, llm = route_with(router_prompt, "not json", "still not json")
    decision = router.route("hmm")
    assert decision.route == "clarify" and decision.confidence == 0.0
    assert decision.attempts == 2 and len(llm.calls) == 2


def test_low_confidence_becomes_clarify(router_prompt) -> None:
    router, _ = route_with(
        router_prompt, '{"route": "admin", "confidence": 0.4, "reason": "Unsure."}'
    )
    assert router.route("the thing from before").route == "clarify"


def test_agent_offers_only_the_routes_tools(make_app) -> None:
    app, llm = make_app([
        reply('{"route": "academic", "confidence": 0.9, "reason": "Exam date."}'),
        tool_calls(("check_timetable", {})),
        reply("15 December."),
    ], use_router=True)
    session = app.agent.new_session(RAVI)

    result = app.agent.run_turn(session, "When is my lab exam?")

    assert result.status == "answered"
    assert set(llm.calls[1].tool_names) == set(ROUTE_TOOLS["academic"])
    assert "check_fee_status" not in llm.calls[1].tool_names
    assert app.tracer.records[-1]["route"]["route"] == "academic"


def test_clarify_route_asks_without_calling_tools(make_app) -> None:
    app, llm = make_app([
        reply('{"route": "clarify", "confidence": 0.9, "reason": "No request."}'),
    ], use_router=True)
    session = app.agent.new_session(RAVI)

    result = app.agent.run_turn(session, "help")

    assert result.status == "clarify"
    assert result.reply == CLARIFY_REPLY
    assert len(llm.calls) == 1
    assert session.history[-1] == {"role": "assistant", "content": CLARIFY_REPLY}


def test_escalation_hands_off_to_a_human(make_app, memory) -> None:
    app, llm = make_app([
        reply('{"route": "escalate", "confidence": 0.95, "reason": "Fee waiver request."}'),
    ], use_router=True)
    session = app.agent.new_session(RAVI)

    result = app.agent.run_turn(session, "Please waive my late fee, I can't pay")

    assert result.status == "escalated"
    escalations = memory.escalations_for(RAVI)
    assert len(escalations) == 1
    assert escalations[0]["reason"] == "Fee waiver request."
    assert "late fee" in escalations[0]["summary"]
    assert escalations[0]["escalation_id"] in result.reply
    assert len(llm.calls) == 1


def test_router_is_skipped_while_an_approval_is_pending(make_app, memory) -> None:
    app, llm = make_app([
        reply('{"route": "admin", "confidence": 0.9, "reason": "Ticket."}'),
        tool_calls(("create_ticket", {"category": "admin", "department": "Hostel office",
                                      "summary": "Fan broken"})),
        reply("Done."),
    ], use_router=True)
    session = app.agent.new_session(RAVI)
    app.agent.run_turn(session, "raise a ticket about my fan")

    app.agent.run_turn(session, "yes")

    assert len(memory.tickets_for(RAVI)) == 1
    assert len(llm.calls) == 3
