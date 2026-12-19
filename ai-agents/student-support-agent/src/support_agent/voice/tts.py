"""Text to speech."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class SynthesisError(RuntimeError):
    pass


class Synthesizer(Protocol):
    def synthesize(self, text: str, out_path: Path) -> Path: ...


class TextFileSynthesizer:
    """Offline stand-in: writes the text that would be spoken to a .txt file."""

    def synthesize(self, text: str, out_path: Path) -> Path:
        path = out_path.with_suffix(".txt")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class EdgeTTSSynthesizer:
    """Microsoft Edge neural voices: pip install edge-tts (needs internet)."""

    def __init__(self, voice: str = "en-IN-NeerjaNeural") -> None:
        self.voice = voice

    def synthesize(self, text: str, out_path: Path) -> Path:
        import asyncio

        import edge_tts

        path = out_path.with_suffix(".mp3")
        path.parent.mkdir(parents=True, exist_ok=True)
        asyncio.run(edge_tts.Communicate(text, self.voice).save(str(path)))
        return path


class Pyttsx3Synthesizer:
    """Offline system voices: pip install pyttsx3."""

    def synthesize(self, text: str, out_path: Path) -> Path:
        import pyttsx3

        path = out_path.with_suffix(".wav")
        path.parent.mkdir(parents=True, exist_ok=True)
        engine = pyttsx3.init()
        engine.save_to_file(text, str(path))
        engine.runAndWait()
        return path
