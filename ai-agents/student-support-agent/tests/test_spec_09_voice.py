"""SPEC-09: a robust spoken turn."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from helpers import RAVI

from support_agent.llm.scripted import reply, tool_calls
from support_agent.voice.pipeline import (
    FALLBACK_TO_TEXT_REPLY,
    REPROMPT_REPLY,
    STT_ERROR_REPLY,
    VoiceSession,
    to_speakable,
)
from support_agent.voice.stt import Transcript, TranscriptionError
from support_agent.voice.tts import SynthesisError

TITLES = {
    "academic_regulations": "Academic Regulations",
    "fee_policy": "Fee Policy",
    "lab_manual": "Laboratory Manual and Record Rules",
}


class FakeTranscriber:
    def __init__(self, *items: Transcript | Exception) -> None:
        self.items = list(items)

    def transcribe(self, audio_path: Path) -> Transcript:
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeSynthesizer:
    def __init__(self, fail: bool = False) -> None:
        self.spoken: list[str] = []
        self.fail = fail

    def synthesize(self, text: str, out_path: Path) -> Path:
        if self.fail:
            raise SynthesisError("speaker unavailable")
        self.spoken.append(text)
        return out_path.with_suffix(".txt")


def voice(make_app, tmp_path, script, transcriber, synthesizer=None):  # type: ignore[no-untyped-def]
    app, llm = make_app(script)
    synthesizer = synthesizer or FakeSynthesizer()
    session = VoiceSession(
        app.agent, app.agent.new_session(RAVI), transcriber, synthesizer,
        tmp_path / "voice", TITLES,
    )
    return session, llm, synthesizer, app


# ---------------------------------------------------------------- to_speakable


def test_markdown_is_removed() -> None:
    text = "## Result\n**You are eligible.** See `CS3511`:\n- Submit the record\n- Pay nothing"
    spoken = to_speakable(text, TITLES)
    for symbol in ("#", "*", "`", "\n-"):
        assert symbol not in spoken
    assert "You are eligible." in spoken and "Submit the record" in spoken


def test_citations_become_spoken_sources() -> None:
    text = (
        "You need 75% attendance [academic_regulations#2-attendance-requirements:0]. "
        "Dues block the hall ticket [fee_policy#5-hall-ticket-withholding:0]."
    )
    spoken = to_speakable(text, TITLES)
    assert "[" not in spoken and "#" not in spoken
    assert "according to the Academic Regulations" in spoken
    assert "according to the Fee Policy" in spoken


def test_links_keep_their_text_only() -> None:
    spoken = to_speakable("Pay on the [student portal](https://portal.bit.example).", TITLES)
    assert spoken == "Pay on the student portal."


def test_long_replies_are_cut_at_a_sentence_and_flagged() -> None:
    sentences = [f"This is sentence number {i} of a long answer." for i in range(1, 21)]
    spoken = to_speakable(" ".join(sentences), TITLES, max_words=40)
    body = spoken.replace(" I've put the full details in the text reply.", "")
    assert spoken.endswith("I've put the full details in the text reply.")
    assert len(body.split()) <= 40
    assert body.endswith(".")
    assert body in " ".join(sentences)


def test_short_replies_are_not_flagged() -> None:
    assert to_speakable("Your exam is on 15 December.", TITLES) == "Your exam is on 15 December."


# -------------------------------------------------------------- VoiceSession


def test_low_confidence_reprompts_without_calling_the_agent(make_app, tmp_path) -> None:
    session, llm, synth, _ = voice(
        make_app, tmp_path, [], FakeTranscriber(Transcript("uh fees mumble", 0.3))
    )
    turn = session.handle_audio(tmp_path / "a.wav")
    assert turn.status == "reprompt"
    assert turn.spoken_text == REPROMPT_REPLY
    assert llm.calls == []
    assert synth.spoken == [REPROMPT_REPLY]


def test_empty_transcripts_reprompt_and_two_in_a_row_fall_back_to_text(make_app, tmp_path) -> None:
    session, llm, _, _ = voice(
        make_app, tmp_path, [],
        FakeTranscriber(Transcript("   ", 0.9), Transcript("", 0.9)),
    )
    first = session.handle_audio(tmp_path / "a.wav")
    second = session.handle_audio(tmp_path / "b.wav")
    assert first.status == "reprompt"
    assert second.status == "fallback_to_text"
    assert second.spoken_text == FALLBACK_TO_TEXT_REPLY


def test_a_good_transcript_resets_the_reprompt_counter(make_app, tmp_path) -> None:
    session, _, _, _ = voice(
        make_app, tmp_path, [reply("Your exam is on 15 December.")],
        FakeTranscriber(Transcript("", 0.9), Transcript("When is my exam", 0.92),
                        Transcript("", 0.9)),
    )
    session.handle_audio(tmp_path / "a.wav")
    session.handle_audio(tmp_path / "b.wav")
    third = session.handle_audio(tmp_path / "c.wav")
    assert third.status == "reprompt"


def cite_first_result(system, messages, tools):  # type: ignore[no-untyped-def]
    citation = json.loads(messages[-1]["content"])["data"]["results"][0]["citation"]
    return reply(f"**Yes.** You need 75% attendance [{citation}].")


def test_successful_turn_speaks_a_speakable_reply(make_app, tmp_path) -> None:
    session, llm, synth, _ = voice(
        make_app, tmp_path,
        [tool_calls(("search_policy", {"query": "minimum attendance"})), cite_first_result],
        FakeTranscriber(Transcript("What is the attendance rule", 0.9)),
    )
    turn = session.handle_audio(tmp_path / "a.wav")
    assert turn.status == "answered"
    assert turn.reply_text.startswith("**Yes.** You need 75% attendance [")
    assert synth.spoken == [turn.spoken_text]
    assert "**" not in turn.spoken_text and "[" not in turn.spoken_text
    assert "according to the Academic Regulations" in turn.spoken_text
    assert llm.calls[0].messages[-1]["content"] == "What is the attendance rule"


def test_transcription_errors_do_not_crash(make_app, tmp_path) -> None:
    session, llm, _, _ = voice(
        make_app, tmp_path, [], FakeTranscriber(TranscriptionError("mic unplugged"))
    )
    turn = session.handle_audio(tmp_path / "a.wav")
    assert turn.status == "stt_error"
    assert turn.spoken_text == STT_ERROR_REPLY
    assert llm.calls == []


def test_speech_synthesis_errors_still_return_the_text(make_app, tmp_path) -> None:
    session, _, _, _ = voice(
        make_app, tmp_path, [reply("Your exam is on 15 December.")],
        FakeTranscriber(Transcript("When is my exam", 0.9)), FakeSynthesizer(fail=True),
    )
    turn = session.handle_audio(tmp_path / "a.wav")
    assert turn.status == "tts_error"
    assert turn.reply_text == "Your exam is on 15 December."
    assert turn.audio_path is None


@pytest.mark.parametrize("spoken_reply,tickets", [("yes go ahead", 1), ("no thanks", 0)])
def test_approval_works_by_voice(make_app, tmp_path, memory, spoken_reply, tickets) -> None:
    session, _, _, _ = voice(
        make_app, tmp_path,
        [tool_calls(("create_ticket", {"category": "admin", "department": "Hostel office",
                                       "summary": "Fan broken"})),
         reply("Done.")],
        FakeTranscriber(Transcript("raise a ticket about my fan", 0.9),
                        Transcript(spoken_reply, 0.9)),
    )
    first = session.handle_audio(tmp_path / "a.wav")
    assert first.status == "awaiting_approval"
    session.handle_audio(tmp_path / "b.wav")
    assert len(memory.tickets_for(RAVI)) == tickets
