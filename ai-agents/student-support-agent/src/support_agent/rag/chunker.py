"""Split markdown policy documents into chunks that can be searched and cited.

Chunk ids have the form ``<source>#<section-slug>:<n>``, for example
``fee_policy#5-hall-ticket-withholding:0``. The part before the colon is the
section id, which is what workflows and answers cite.
"""

from __future__ import annotations

from dataclasses import dataclass

from support_agent.rag.text import normalize_space, slugify, split_sentences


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
    lines: list[str] = []

    def flush() -> None:
        if not lines:
            return
        body = normalize_space(" ".join(lines))
        lines.clear()
        if not body:
            return
        sentences = _expand_sentences(split_sentences(body), max_chars)
        for chunk_text in _pack_sentences(sentences, max_chars=max_chars, overlap=overlap):
            chunks.append(_make_chunk(source, title, heading, chunk_text, chunks))

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            flush()
            heading = stripped.lstrip("#").strip()
            continue
        if stripped:
            lines.append(stripped)
    flush()
    return chunks


def _expand_sentences(sentences: list[str], max_chars: int) -> list[str]:
    """Keep whole sentences, splitting only a single sentence longer than max_chars."""
    expanded: list[str] = []
    for sentence in sentences:
        if len(sentence) <= max_chars:
            expanded.append(sentence)
            continue
        current = ""
        for word in sentence.split():
            if current and len(current) + 1 + len(word) > max_chars:
                expanded.append(current)
                current = word
            elif not current and len(word) > max_chars:
                for start in range(0, len(word), max_chars):
                    expanded.append(word[start : start + max_chars])
            else:
                current = f"{current} {word}".strip()
        if current:
            expanded.append(current)
    return expanded


def _pack_sentences(
    sentences: list[str], *, max_chars: int, overlap: int
) -> list[str]:
    """Group sentences into chunks with whole-sentence overlap within one section."""
    packed: list[str] = []
    current: list[str] = []
    current_len = 0

    for sentence in sentences:
        needed = len(sentence) if not current else current_len + 1 + len(sentence)
        if current and needed > max_chars:
            packed.append(" ".join(current))
            tail = _overlap_tail(current, overlap, max_chars - len(sentence) - 1)
            current = [*tail, sentence]
            current_len = len(" ".join(current))
        else:
            current.append(sentence)
            current_len = needed

    if current:
        packed.append(" ".join(current))
    return packed


def _overlap_tail(sentences: list[str], overlap: int, max_prefix_len: int) -> list[str]:
    """Return trailing whole sentences whose joined length fits overlap and prefix limit."""
    limit = min(overlap, max_prefix_len)
    if limit <= 0:
        return []
    tail: list[str] = []
    tail_len = 0
    for sentence in reversed(sentences):
        candidate_len = len(sentence) if not tail else tail_len + 1 + len(sentence)
        if candidate_len > limit:
            break
        tail.append(sentence)
        tail_len = candidate_len
    tail.reverse()
    return tail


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
