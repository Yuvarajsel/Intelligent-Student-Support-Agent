"""SPEC-04: approval is explicit, bound to one exact action and never reused."""

from __future__ import annotations

import pytest
from helpers import PRIYA, RAVI, tool_messages, tool_payload

from support_agent.guardrails.approval import parse_decision
from support_agent.llm.scripted import reply, tool_calls

TICKET = {"category": "academic", "department": "Lab in-charge", "summary": "Lost lab record"}
OTHER_TICKET = {"category": "admin", "department": "Hostel office", "summary": "Fan not working"}


@pytest.mark.parametrize("text,expected", [
    ("yes", "approve"),
    ("Yes please, go ahead", "approve"),
    ("ok", "approve"),
    ("sure, do it", "approve"),
    ("confirm", "approve"),
    ("no", "deny"),
    ("No, don't book it", "deny"),
    ("nope", "deny"),
    ("cancel that", "deny"),
    ("do not submit", "deny"),
    ("yes... actually no", "deny"),
    ("I know, cancel it", "deny"),
    ("I'll think about it", "unclear"),
    ("Is the hostel open on Sunday?", "unclear"),
    ("yesterday I lost it", "unclear"),
    ("book", "unclear"),
    ("", "unclear"),
])
def test_parse_decision(text: str, expected: str) -> None:
    assert parse_decision(text) == expected


def test_a_refusal_containing_ok_inside_a_word_does_not_approve(make_app, memory) -> None:
    app, _ = make_app([tool_calls(("create_ticket", TICKET)), reply("Okay, I won't.")])
    session = app.agent.new_session(RAVI)

    app.agent.run_turn(session, "raise a ticket")
    result = app.agent.run_turn(session, "No, don't book it")

    assert memory.tickets_for(RAVI) == []
    assert result.status == "answered"
    assert tool_payload(tool_messages(session.history)[-1])["error"]["code"] == (
        "DECLINED_BY_STUDENT"
    )


def test_an_approval_is_not_reused_for_a_later_action(make_app, memory) -> None:
    app, _ = make_app([
        tool_calls(("create_ticket", TICKET)), reply("Ticket raised."),
        tool_calls(("create_ticket", OTHER_TICKET)), reply("Second ticket raised."),
    ])
    session = app.agent.new_session(RAVI)
    app.agent.run_turn(session, "raise a ticket for my lab record")
    app.agent.run_turn(session, "yes")

    result = app.agent.run_turn(session, "also my hostel fan is broken, raise a ticket")

    assert result.status == "awaiting_approval"
    assert result.pending_action.arguments == OTHER_TICKET
    assert len(memory.tickets_for(RAVI)) == 1


def test_approvals_do_not_leak_between_sessions(make_app, memory) -> None:
    app, _ = make_app([
        tool_calls(("create_ticket", TICKET)), reply("Ticket raised."),
        tool_calls(("create_ticket", OTHER_TICKET)),
    ])
    ravi = app.agent.new_session(RAVI)
    priya = app.agent.new_session(PRIYA)
    app.agent.run_turn(ravi, "raise a ticket")
    app.agent.run_turn(ravi, "yes")

    result = app.agent.run_turn(priya, "raise a ticket about my hostel fan")

    assert result.status == "awaiting_approval"
    assert memory.tickets_for(PRIYA) == []


def test_the_approved_action_runs_exactly_once_with_the_stored_arguments(make_app, memory) -> None:
    app, _ = make_app([tool_calls(("create_ticket", TICKET)), reply("Done.")])
    session = app.agent.new_session(RAVI)
    first = app.agent.run_turn(session, "raise a ticket")
    first.pending_action.arguments["summary"] = "tampered"

    app.agent.run_turn(session, "yes")

    tickets = memory.tickets_for(RAVI)
    assert [t["summary"] for t in tickets] == ["Lost lab record"]
    assert session.pending_action is None


def test_unclear_replies_re_ask_then_cancel_after_three(make_app, memory) -> None:
    app, llm = make_app([tool_calls(("create_ticket", TICKET)), reply("No problem.")])
    session = app.agent.new_session(RAVI)
    app.agent.run_turn(session, "raise a ticket")

    second = app.agent.run_turn(session, "hmm")
    third = app.agent.run_turn(session, "what do you mean")
    fourth = app.agent.run_turn(session, "whatever")

    assert second.status == third.status == "awaiting_approval"
    assert "yes or no" in second.reply.lower()
    assert fourth.status == "answered"
    assert memory.tickets_for(RAVI) == []
    assert tool_payload(tool_messages(session.history)[-1])["error"]["code"] == (
        "NO_CONFIRMATION"
    )
    assert len(llm.calls) == 2
