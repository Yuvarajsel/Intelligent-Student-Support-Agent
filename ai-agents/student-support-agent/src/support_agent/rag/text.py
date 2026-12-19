"""Text helpers shared by the chunker, embedder and keyword search."""

from __future__ import annotations

import re

STOPWORDS = frozenset(
    """a an and are as at be by can do does for from has have i if in is it its me my
    of on or our so that the their them then there these this to was we were what when
    where which who will with you your am been being into about after before than
    should would could please""".split()
)

_TOKEN = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*")
_SENTENCE_END = re.compile(r"(?<=[.!?])(?<!Rs\.)\s+(?=[A-Z0-9(\"'])")


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens without stopwords. Keeps codes like 'ac-7' and '2026-12-15'."""
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS]


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text.strip()) if s.strip()]


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def normalize_space(text: str) -> str:
    return " ".join(text.split())
