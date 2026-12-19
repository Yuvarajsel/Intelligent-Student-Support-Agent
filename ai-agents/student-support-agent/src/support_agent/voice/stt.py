"""Speech to text."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class TranscriptionError(RuntimeError):
    pass


@dataclass
class Transcript:
    text: str
    confidence: float
    language: str = "en"


class Transcriber(Protocol):
    def transcribe(self, audio_path: Path) -> Transcript: ...


class SidecarTranscriber:
    """Offline stand-in: reads `<audio file>.txt` next to the audio file.

    The first line may be `confidence: 0.42`; the rest is the spoken text. Use it
    to test the voice pipeline without a microphone or a speech model.
    """

    def transcribe(self, audio_path: Path) -> Transcript:
        sidecar = audio_path.with_suffix(audio_path.suffix + ".txt")
        if not sidecar.is_file():
            raise TranscriptionError(f"No transcript file at {sidecar}")
        lines = sidecar.read_text(encoding="utf-8").splitlines()
        confidence = 0.95
        if lines and lines[0].lower().startswith("confidence:"):
            confidence = float(lines[0].split(":", 1)[1])
            lines = lines[1:]
        return Transcript(text=" ".join(lines).strip(), confidence=confidence)


class WhisperTranscriber:
    """Local Whisper via faster-whisper: pip install faster-whisper."""

    def __init__(self, model_size: str = "base") -> None:
        from faster_whisper import WhisperModel

        self.model = WhisperModel(model_size, compute_type="int8")

    def transcribe(self, audio_path: Path) -> Transcript:
        segments, info = self.model.transcribe(str(audio_path))
        segments = list(segments)
        text = " ".join(s.text.strip() for s in segments).strip()
        if not segments:
            return Transcript(text="", confidence=0.0, language=info.language)
        # avg_logprob is negative; map it roughly onto 0..1.
        mean_logprob = sum(s.avg_logprob for s in segments) / len(segments)
        confidence = max(0.0, min(1.0, 1.0 + mean_logprob))
        return Transcript(text=text, confidence=confidence, language=info.language)
