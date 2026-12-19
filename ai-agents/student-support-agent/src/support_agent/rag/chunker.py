"""Split markdown policy documents into chunks that can be searched and cited.

Chunk ids have the form ``<source>#<section-slug>:<n>``, for example
``fee_policy#5-hall-ticket-withholding:0``. The part before the colon is the
section id, which is what workflows and answers cite.
"""

from __future__ import annotations

from dataclasses import dataclass

from support_agent.rag.text import slugify


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    source_title: str
    section: str
    text: str

    @property
    def section_id(self) -> str:
        return self.id.rsplit(":", 1)[0]


def document_title(text: str, source: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return source.replace("_", " ").title()


def chunk_markdown(
    text: str,
    source: str,
    *,
    max_chars: int = 500,
    overlap: int = 80,
) -> list[Chunk]:
    """Return the chunks of one markdown document, in document order."""
    title = document_title(text, source)
    chunks: list[Chunk] = []
    heading = title
    buffer = ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            continue
        if not stripped:
            continue
        if buffer and len(buffer) + len(stripped) + 1 > max_chars:
            chunks.append(_make_chunk(source, title, heading, buffer, chunks))
            buffer = buffer[-overlap:]
        buffer = f"{buffer} {stripped}".strip()
    return chunks


def _make_chunk(
    source: str, title: str, heading: str, text: str, existing: list[Chunk]
) -> Chunk:
    section_id = f"{source}#{slugify(heading)}"
    index = sum(1 for c in existing if c.section_id == section_id)
    return Chunk(
        id=f"{section_id}:{index}",
        source=source,
        source_title=title,
        section=heading,
        text=text,
    )
