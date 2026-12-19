"""One spoken turn: audio in, agent, audio out. See SPEC-09."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

from support_agent.agent_loop.loop import Agent
from support_agent.memory.session import Session
from support_agent.voice.stt import Transcriber
from support_agent.voice.tts import Synthesizer

REPROMPT_REPLY = "Sorry, I didn't catch that. Could you say it again?"
FALLBACK_TO_TEXT_REPLY = (
    "I'm having trouble hearing you. Please type your question instead."
)
STT_ERROR_REPLY = "Sorry, something went wrong with the audio. Please try again or type instead."


@dataclass
class VoiceTurn:
    status: str
    transcript: str
    reply_text: str
    spoken_text: str
    audio_path: Path | None = None
    run_id: str | None = None


def to_speakable(text: str, source_titles: dict[str, str], max_words: int = 60) -> str:
    """Rewrite a text reply so it sounds natural when read aloud."""
    raise NotImplementedError("SPEC-09: make replies speakable")


class VoiceSession:
    def __init__(
        self,
        agent: Agent,
        session: Session,
        transcriber: Transcriber,
        synthesizer: Synthesizer,
        out_dir: Path,
        source_titles: dict[str, str] | None = None,
        *,
        min_confidence: float = 0.6,
        max_spoken_words: int = 60,
    ) -> None:
        self.agent = agent
        self.session = session
        self.transcriber = transcriber
        self.synthesizer = synthesizer
        self.out_dir = out_dir
        self.source_titles = source_titles or {}
        self.min_confidence = min_confidence
        self.max_spoken_words = max_spoken_words

    def handle_audio(self, audio_path: Path) -> VoiceTurn:
        transcript = self.transcriber.transcribe(audio_path)
        result = self.agent.run_turn(self.session, transcript.text)
        out = self.synthesizer.synthesize(result.reply, self.out_dir / uuid.uuid4().hex[:8])
        return VoiceTurn(
            status=result.status,
            transcript=transcript.text,
            reply_text=result.reply,
            spoken_text=result.reply,
            audio_path=out,
            run_id=result.run_id,
        )
