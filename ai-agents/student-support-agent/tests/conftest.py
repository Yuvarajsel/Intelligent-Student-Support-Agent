"""Shared fixtures. Tests never call a real model: they use ScriptedLLM."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from helpers import RAVI, TODAY

from support_agent.app import AppComponents, build_app
from support_agent.campus_data import CampusData
from support_agent.config import PROJECT_ROOT, Settings
from support_agent.llm.scripted import ScriptedLLM
from support_agent.memory.store import MemoryStore
from support_agent.rag.embedder import HashingEmbedder
from support_agent.rag.index import load_chunks
from support_agent.rag.retriever import VectorRetriever
from support_agent.tools.builtin import build_registry
from support_agent.tools.registry import ToolContext


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    for name in ("SUPPORT_AGENT_FAULTS", "SUPPORT_AGENT_RETRIEVER", "LLM_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    base = Settings.from_env(PROJECT_ROOT)
    return replace(base, faults="", retriever="vector", llm_provider="offline", today=TODAY)


@pytest.fixture
def campus(settings: Settings) -> CampusData:
    return CampusData.from_dir(settings.data_dir)


@pytest.fixture
def chunks(settings: Settings):  # type: ignore[no-untyped-def]
    return load_chunks(settings.docs_dir)


@pytest.fixture
def retriever(chunks) -> VectorRetriever:  # type: ignore[no-untyped-def]
    return VectorRetriever(chunks, HashingEmbedder())


@pytest.fixture
def memory() -> MemoryStore:
    return MemoryStore(":memory:")


@pytest.fixture
def registry():  # type: ignore[no-untyped-def]
    return build_registry()


@pytest.fixture
def tool_context(campus, memory, retriever) -> Callable[[str], ToolContext]:  # type: ignore[no-untyped-def]
    def make(student_id: str = RAVI) -> ToolContext:
        return ToolContext(
            student_id=student_id, campus=campus, memory=memory, retriever=retriever, today=TODAY
        )

    return make


@pytest.fixture
def make_app(settings, memory, retriever, tmp_path: Path):  # type: ignore[no-untyped-def]
    """Build the full app around a ScriptedLLM: make_app([responses...], **options)."""

    def make(script: list, **options) -> tuple[AppComponents, ScriptedLLM]:  # type: ignore[no-untyped-def]
        llm = ScriptedLLM(script)
        components = build_app(
            settings,
            llm=llm,
            retriever=options.pop("retriever", retriever),
            memory=memory,
            log_dir=tmp_path / "logs",
            today=TODAY,
            **options,
        )
        return components, llm

    return make
