"""Build the policy index from data/documents."""

from __future__ import annotations

from pathlib import Path

from support_agent.rag.chunker import Chunk, chunk_markdown, document_title
from support_agent.rag.embedder import Embedder, HashingEmbedder
from support_agent.rag.retriever import HybridRetriever, Retriever, VectorRetriever


def load_chunks(docs_dir: Path, *, max_chars: int = 500, overlap: int = 80) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(docs_dir.glob("*.md")):
        chunks.extend(
            chunk_markdown(
                path.read_text(encoding="utf-8"), path.stem, max_chars=max_chars, overlap=overlap
            )
        )
    return chunks


def source_titles(docs_dir: Path) -> dict[str, str]:
    return {
        path.stem: document_title(path.read_text(encoding="utf-8"), path.stem)
        for path in sorted(docs_dir.glob("*.md"))
    }


def build_retriever(
    docs_dir: Path, kind: str = "vector", embedder: Embedder | None = None
) -> Retriever:
    chunks = load_chunks(docs_dir)
    embedder = embedder or HashingEmbedder()
    if kind == "hybrid":
        return HybridRetriever(chunks, embedder)
    if kind == "vector":
        return VectorRetriever(chunks, embedder)
    raise ValueError(f"Unknown retriever kind: {kind!r}")
