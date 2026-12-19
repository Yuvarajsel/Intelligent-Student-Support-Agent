"""SPEC-03: the loop handles several tool calls per step and never crashes at the step limit."""

from __future__ import annotations

from helpers import RAVI, assert_history_is_well_formed, tool_messages, tool_payload

from support_agent.agent_loop.loop import STEP_LIMIT_REPLY
from support_agent.llm.scripted import reply, tool_calls


def test_every_tool_call_in_a_step_is_executed_in_order(make_app) -> None:
    step = tool_calls(("check_fee_status", {}), ("check_timetable", {}), ("check_lab_records", {}))
    app, llm = make_app([step, reply("Fees are clear; your lab practical is on 15 Dec.")])
    session = app.agent.new_session(RAVI)

    result = app.agent.run_turn(session, "Am I ready for exams?")

    assert result.status == "answered"
    results = tool_messages(session.history)
    assert [m["tool_call_id"] for m in results] == [c.id for c in step.tool_calls]
    assert [m["name"] for m in results] == ["check_fee_status", "check_timetable",
                                             "check_lab_records"]
    assert all(tool_payload(m)["ok"] for m in results)
    assert_history_is_well_formed(llm.calls[1].messages)
    assert result.tools_used == ["check_fee_status", "check_timetable", "check_lab_records"]


def test_approval_call_in_a_mixed_step_pauses_and_later_calls_are_skipped(make_app, memory) -> None:
    step = tool_calls(
        ("check_timetable", {}),
        ("create_ticket", {"category": "academic", "department": "Lab in-charge",
                           "summary": "Need extra lab slot"}),
        ("check_lab_records", {}),
    )
    app, llm = make_app([step, reply("Ticket raised.")])
    session = app.agent.new_session(RAVI)

    first = app.agent.run_turn(session, "Book me an extra lab slot")

    assert first.status == "awaiting_approval"
    assert first.pending_action.call_id == step.tool_calls[1].id
    results = tool_messages(session.history)
    assert [m["tool_call_id"] for m in results] == [step.tool_calls[0].id, step.tool_calls[2].id]
    assert tool_payload(results[1])["error"]["code"] == "SKIPPED_AWAITING_APPROVAL"

    second = app.agent.run_turn(session, "yes")

    assert second.status == "answered"
    assert len(memory.tickets_for(RAVI)) == 1
    final_messages = llm.calls[-1].messages
    answered = {m["tool_call_id"] for m in final_messages if m["role"] == "tool"}
    assert answered == {c.id for c in step.tool_calls}
    assert [m["role"] for m in final_messages].count("user") == 1


def test_step_limit_returns_a_fallback_instead_of_crashing(make_app) -> None:
    looping = [tool_calls(("check_timetable", {})) for _ in range(10)]
    app, llm = make_app(looping)
    app.agent.max_steps = 3
    session = app.agent.new_session(RAVI)

    result = app.agent.run_turn(session, "When is my exam?")

    assert result.status == "step_limit"
    assert result.reply == STEP_LIMIT_REPLY
    assert len(llm.calls) == 3
    assert session.history[-1] == {"role": "assistant", "content": STEP_LIMIT_REPLY}
    assert app.tracer.records[-1]["status"] == "step_limit"


def test_unknown_tool_is_reported_back_to_the_model(make_app) -> None:
    app, llm = make_app([tool_calls(("reset_password", {})), reply("I can't do that.")])
    session = app.agent.new_session(RAVI)

    result = app.agent.run_turn(session, "Reset my portal password")

    assert result.status == "answered"
    assert tool_payload(tool_messages(session.history)[0])["error"]["code"] == "UNKNOWN_TOOL"
    assert_history_is_well_formed(llm.calls[1].messages)
