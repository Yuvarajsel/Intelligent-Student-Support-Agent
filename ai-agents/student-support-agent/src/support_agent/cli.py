"""Command-line interface.

    python -m support_agent chat --student BIT2023CS045
    python -m support_agent voice --student BIT2023CS045 samples/audio/fee_question.wav
    python -m support_agent search "minimum attendance"
    python -m support_agent students
    python -m support_agent ping
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from support_agent.campus_data import CampusData
from support_agent.config import Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="support_agent", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    chat = sub.add_parser("chat", help="Chat with the agent in the terminal.")
    chat.add_argument("--student", required=True)
    chat.add_argument("--router", action="store_true", help="Enable routing (SPEC-10).")

    voice = sub.add_parser("voice", help="Run one or more spoken turns from audio files.")
    voice.add_argument("--student", required=True)
    voice.add_argument("--stt", choices=["sidecar", "whisper"], default="sidecar")
    voice.add_argument("--tts", choices=["text", "edge", "pyttsx3"], default="text")
    voice.add_argument("audio", nargs="+", type=Path)

    search = sub.add_parser("search", help="Search the policy documents.")
    search.add_argument("query")
    search.add_argument("--top-k", type=int, default=3)

    sub.add_parser("students", help="List the mock student ids.")
    sub.add_parser("ping", help="Check the Nexus API connection with one short request.")

    args = parser.parse_args(argv)
    settings = Settings.from_env()

    if args.command == "students":
        campus = CampusData.from_dir(settings.data_dir)
        for student_id in campus.student_ids():
            student = campus.get_student(student_id) or {}
            print(f"{student_id}  {student.get('name')}  ({student.get('department')})")
        return 0

    if args.command == "ping":
        from support_agent.llm.base import LLMError
        from support_agent.llm.factory import create_llm

        try:
            llm = create_llm(settings.llm_provider, settings.llm_model)
            response = llm.complete("Reply with one short sentence.", [
                {"role": "user", "content": "Say hello to a BIT student."}], [])
        except LLMError as exc:
            print(f"Connection failed: {exc}")
            return 1
        print(f"Provider: {settings.llm_provider}  Model: {getattr(llm, 'model', '-')}")
        print(f"Endpoint: {getattr(llm, 'endpoint', '-')}")
        print(f"Response id: {response.response_id or '-'}")
        print(f"Reply: {response.text}")
        return 0

    if args.command == "search":
        from support_agent.rag.index import build_retriever

        retriever = build_retriever(settings.docs_dir, settings.retriever)
        results = retriever.search(args.query, top_k=args.top_k)
        if not results:
            print("No relevant passages found.")
        for result in results:
            print(f"[{result.chunk.id}] score={result.score:.3f}\n  {result.chunk.text}\n")
        return 0

    from support_agent.app import build_app

    components = build_app(settings, use_router=getattr(args, "router", False))
    agent = components.agent
    session = agent.new_session(args.student.upper())

    if args.command == "voice":
        from support_agent.voice.pipeline import VoiceSession

        voice_session = VoiceSession(
            agent, session, _transcriber(args.stt), _synthesizer(args.tts),
            settings.project_root / "voice_out", components.source_titles,
        )
        for audio in args.audio:
            turn = voice_session.handle_audio(audio)
            print(f"You said: {turn.transcript}\nAgent ({turn.status}): {turn.spoken_text}")
            print(f"Audio: {turn.audio_path}\n")
        return 0

    print(f"Signed in as {session.student_id}. Type 'quit' to exit.\n")
    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if text.lower() in {"quit", "exit"}:
            return 0
        if not text:
            continue
        result = agent.run_turn(session, text)
        print(f"agent [{result.status}]> {result.reply}\n")


def _transcriber(kind: str):  # type: ignore[no-untyped-def]
    from support_agent.voice import stt

    return stt.WhisperTranscriber() if kind == "whisper" else stt.SidecarTranscriber()


def _synthesizer(kind: str):  # type: ignore[no-untyped-def]
    from support_agent.voice import tts

    return {"edge": tts.EdgeTTSSynthesizer, "pyttsx3": tts.Pyttsx3Synthesizer}.get(
        kind, tts.TextFileSynthesizer
    )()


if __name__ == "__main__":
    sys.exit(main())
