"""One spoken turn: audio in, agent, audio out. See SPEC-09."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from support_agent.agent_loop.loop import Agent
from support_agent.memory.session import Session
from support_agent.rag.text import split_sentences
from support_agent.voice.stt import Transcriber
from support_agent.voice.tts import Synthesizer

REPROMPT_REPLY = "Sorry, I didn't catch that. Could you say it again?"
FALLBACK_TO_TEXT_REPLY = (
    "I'm having trouble hearing you. Please type your question instead."
)
STT_ERROR_REPLY = "Sorry, something went wrong with the audio. Please try again or type instead."
LONG_REPLY_NOTE = "I've put the full details in the text reply."

_CITATION_RE = re.compile(r" ?\[([a-z0-9_]+)#[a-z0-9-]+:\d+\]")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_HEADING_RE = re.compile(r"^\s*#+\s*")
_LIST_MARKER_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_INLINE_MD_RE = re.compile(r"\*\*|__|\*|`")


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
    def _replace_citation(match: re.Match[str]) -> str:
        source = match.group(1)
        title = source_titles.get(source)
        return f", according to the {title}" if title else ""

    lines: list[str] = []
    for raw_line in text.splitlines():
        line = _HEADING_RE.sub("", raw_line)
        line = _LIST_MARKER_RE.sub("", line)
        line = _LINK_RE.sub(r"\1", line)
        line = _CITATION_RE.sub(_replace_citation, line)
        line = _INLINE_MD_RE.sub("", line)
        line = " ".join(line.split())
        if not line:
            continue
        if line[-1] not in ".!?:":
            line += "."
        lines.append(line)

    cleaned = " ".join(lines)
    if not cleaned:
        return ""
    if len(cleaned.split()) <= max_words:
        return cleaned

    sentences = split_sentences(cleaned)
    kept: list[str] = []
    word_count = 0
    for sentence in sentences:
        words = len(sentence.split())
        if kept and word_count + words > max_words:
            break
        if not kept and words > max_words:
            kept.append(" ".join(sentence.split()[:max_words]))
            break
        kept.append(sentence)
        word_count += words

    return f"{' '.join(kept)} {LONG_REPLY_NOTE}".strip()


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
        self._unheard_count = 0

    def handle_audio(self, audio_path: Path) -> VoiceTurn:
        try:
            transcript = self.transcriber.transcribe(audio_path)
        except Exception:
            out = self._safe_synthesize(STT_ERROR_REPLY)
            return VoiceTurn(
                status="stt_error",
                transcript="",
                reply_text=STT_ERROR_REPLY,
                spoken_text=STT_ERROR_REPLY,
                audio_path=out,
            )

        cleaned_text = transcript.text.strip()
        if not cleaned_text or transcript.confidence < self.min_confidence:
            self._unheard_count += 1
            if self._unheard_count >= 2:
                status, reply = "fallback_to_text", FALLBACK_TO_TEXT_REPLY
            else:
                status, reply = "reprompt", REPROMPT_REPLY
            out = self._safe_synthesize(reply)
            return VoiceTurn(
                status=status,
                transcript=transcript.text,
                reply_text=reply,
                spoken_text=reply,
                audio_path=out,
            )

        self._unheard_count = 0
        result = self.agent.run_turn(self.session, cleaned_text)
        spoken = to_speakable(result.reply, self.source_titles, self.max_spoken_words)
        try:
            out = self.synthesizer.synthesize(spoken, self.out_dir / uuid.uuid4().hex[:8])
        except Exception:
            return VoiceTurn(
                status="tts_error",
                transcript=transcript.text,
                reply_text=result.reply,
                spoken_text=spoken,
                audio_path=None,
                run_id=result.run_id,
            )
        return VoiceTurn(
            status=result.status,
            transcript=transcript.text,
            reply_text=result.reply,
            spoken_text=spoken,
            audio_path=out,
            run_id=result.run_id,
        )

    def _safe_synthesize(self, text: str) -> Path | None:
        try:
            return self.synthesizer.synthesize(text, self.out_dir / uuid.uuid4().hex[:8])
        except Exception:
            return None
