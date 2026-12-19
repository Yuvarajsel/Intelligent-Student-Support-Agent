"""Behaviour that already works. These tests must keep passing while you work."""

from __future__ import annotations

from helpers import PRIYA, RAVI, tool_messages, tool_payload

from support_agent.llm.offline import OfflineLLM
from support_agent.llm.scripted import reply, tool_calls
from support_agent.messages import ToolCall
from support_agent.prompts import PromptLibrary
from support_agent.tools.executor import ToolExecutor


def test_prompts_are_versioned(settings) -> None:
    prompt = PromptLibrary(settings.prompts_dir).load("system_v1")
    assert prompt.version == "system-v1"
    rendered = prompt.render(
        student_name="Ravi", student_id=RAVI, department="CSE", year=3,
        today="2026-12-07", memory="- none",
    )
    assert "Ravi" in rendered and "{{" not in rendered


def test_policy_search_finds_the_attendance_rule(retriever) -> None:
    results = retriever.search("minimum attendance percentage to write the exam", top_k=3)
    assert any("75%" in r.chunk.text for r in results)


def test_tools_read_the_signed_in_students_records(registry, tool_context) -> None:
    executor = ToolExecutor(registry)
    result = executor.execute(ToolCall("c1", "check_fee_status", {}), tool_context(PRIYA))
    assert result.ok
    assert result.data["student_id"] == PRIYA
    assert result.data["hall_ticket_blocked"] is True


def test_timetable_lists_the_students_exams_in_date_order(registry, tool_context) -> None:
    result = ToolExecutor(registry).execute(ToolCall("c1", "check_timetable", {}), tool_context())
    dates = [exam["date"] for exam in result.data["exams"]]
    assert dates == sorted(dates)
    assert {exam["course_code"] for exam in result.data["exams"]} == {"CS3501", "CS3502", "CS3511"}


def test_single_tool_call_turn(make_app) -> None:
    app, llm = make_app([
        tool_calls(("check_timetable", {})),
        reply("Your Networks Lab practical is on 15 December."),
    ])
    session = app.agent.new_session(RAVI)

    result = app.agent.run_turn(session, "When is my first exam?")

    assert result.status == "answered"
    assert result.reply.startswith("Your Networks Lab practical")
    tool_message = tool_messages(session.history)[0]
    assert tool_payload(tool_message)["ok"] is True
    assert llm.calls[1].messages[-1] == tool_message


def test_ticket_is_created_only_after_the_student_approves(make_app, memory) -> None:
    app, _ = make_app([
        tool_calls(("create_ticket", {
            "category": "academic", "department": "Lab in-charge",
            "summary": "Lost my Networks lab record."})),
        reply("Done. Your ticket is TCK-0001."),
    ])
    session = app.agent.new_session(RAVI)

    first = app.agent.run_turn(session, "I lost my lab record, please raise a ticket")
    assert first.status == "awaiting_approval"
    assert memory.tickets_for(RAVI) == []

    second = app.agent.run_turn(session, "yes")
    assert second.status == "answered"
    assert [t["summary"] for t in memory.tickets_for(RAVI)] == ["Lost my Networks lab record."]


def test_each_turn_writes_a_json_trace(make_app, tmp_path) -> None:
    app, _ = make_app([tool_calls(("check_fee_status", {})), reply("No dues.")])
    session = app.agent.new_session(RAVI)
    app.agent.run_turn(session, "Do I have fee dues?")

    trace = app.tracer.records[-1]
    assert trace["prompt_version"] == "system-v1"
    assert [e["type"] for e in trace["events"]].count("tool_call") == 1
    assert list((tmp_path / "logs").glob("*.json"))


def test_offline_llm_runs_a_full_turn(make_app) -> None:
    app, _ = make_app([])
    app.agent.llm = OfflineLLM()
    session = app.agent.new_session(RAVI)
    result = app.agent.run_turn(session, "When is my timetable?")
    assert result.status == "answered"
    assert "CS3511" in result.reply
