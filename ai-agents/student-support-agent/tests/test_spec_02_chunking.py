"""SPEC-02: chunks keep all of the text, stay inside one section and cite it correctly."""

from __future__ import annotations

import re

import pytest

from support_agent.rag.chunker import chunk_markdown
from support_agent.rag.text import normalize_space, slugify, split_sentences

SAMPLE = """# Sample Policy

## 1. First Rule

Alpha rule sentence one. Alpha rule sentence two.

## 2. Second Rule

Beta paragraph one is here.

Beta paragraph two is here.

## 3. Last Rule

Gamma is the final rule of this document.
"""


def sections_of(markdown: str) -> dict[str, str]:
    """Map each heading to the normalised body text under it."""
    sections: dict[str, list[str]] = {}
    current = None
    for line in markdown.splitlines():
        if line.startswith("#"):
            current = line.lstrip("#").strip()
            sections.setdefault(current, [])
        elif line.strip() and current is not None:
            sections[current].append(line.strip())
    return {heading: normalize_space(" ".join(lines)) for heading, lines in sections.items()}


def test_the_last_section_is_not_lost() -> None:
    chunks = chunk_markdown(SAMPLE, "sample", max_chars=200, overlap=0)
    assert any("Gamma is the final rule" in c.text for c in chunks)


def test_every_chunk_belongs_to_exactly_the_section_it_cites() -> None:
    chunks = chunk_markdown(SAMPLE, "sample", max_chars=200, overlap=0)
    sections = sections_of(SAMPLE)
    for chunk in chunks:
        assert chunk.text in sections[chunk.section], chunk
        assert chunk.id.startswith(f"sample#{slugify(chunk.section)}:")
    assert {c.section for c in chunks} == {"1. First Rule", "2. Second Rule", "3. Last Rule"}


def test_no_sentence_of_any_policy_document_is_lost(settings) -> None:
    for path in sorted(settings.docs_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        chunks = chunk_markdown(text, path.stem)
        joined = normalize_space(" ".join(c.text for c in chunks))
        for heading, body in sections_of(text).items():
            if heading == chunks[0].source_title:
                continue
            for sentence in split_sentences(body):
                assert sentence in joined, f"{path.name}: lost {sentence!r}"


def test_chunk_ids_are_unique_and_sequential_per_section(chunks) -> None:
    ids = [c.id for c in chunks]
    assert len(ids) == len(set(ids))
    by_section: dict[str, list[int]] = {}
    for chunk in chunks:
        by_section.setdefault(chunk.section_id, []).append(int(chunk.id.rsplit(":", 1)[1]))
    for numbers in by_section.values():
        assert numbers == list(range(len(numbers)))


def test_known_sections_are_cited_correctly(chunks) -> None:
    by_id = {c.section_id: c for c in chunks}
    assert "75%" in by_id["academic_regulations#2-attendance-requirements"].text
    assert "Form AC-7" in by_id["academic_regulations#3-condonation-of-attendance"].text
    assert "withheld" in by_id["fee_policy#5-hall-ticket-withholding"].text


@pytest.mark.parametrize("max_chars,overlap", [(120, 0), (120, 40), (300, 80)])
def test_long_paragraphs_split_at_sentence_boundaries(max_chars: int, overlap: int) -> None:
    sentences = [f"Sentence number {i} explains part {i} of a long rule." for i in range(1, 13)]
    markdown = "# Doc\n\n## 1. Long Section\n\n" + " ".join(sentences) + "\n"

    chunks = chunk_markdown(markdown, "doc", max_chars=max_chars, overlap=overlap)

    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk.text) <= max_chars
        assert chunk.text.endswith(".")
        assert re.match(r"^[A-Z]", chunk.text), f"chunk starts mid-sentence: {chunk.text!r}"
    joined = " ".join(c.text for c in chunks)
    for sentence in sentences:
        assert sentence in joined


def test_overlap_repeats_whole_sentences_within_a_section() -> None:
    sentences = [f"Rule {i} applies to every student in the institute." for i in range(1, 9)]
    markdown = "# Doc\n\n## 1. Rules\n\n" + " ".join(sentences) + "\n"

    chunks = chunk_markdown(markdown, "doc", max_chars=160, overlap=60)

    for previous, current in zip(chunks, chunks[1:], strict=False):
        last_sentence = split_sentences(previous.text)[-1]
        assert current.text.startswith(last_sentence)
