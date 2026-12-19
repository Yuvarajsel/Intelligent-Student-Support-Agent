"""Check that citations in a final answer come from this turn's retrieval. See SPEC-05."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CITATION_PATTERN = re.compile(r"\[([a-z0-9_]+#[a-z0-9-]+:\d+)\]")

NOT_FOUND_REPLY = (
    "I couldn't find this in the institute documents, so I won't guess. "
    "Please check with the Office of Student Affairs, or I can raise a support ticket for you."
)


@dataclass
class GroundingResult:
    answer: str
    valid_citations: list[str] = field(default_factory=list)
    invalid_citations: list[str] = field(default_factory=list)
    replaced: bool = False


def verify_citations(answer: str, allowed_ids: set[str]) -> GroundingResult:
    raise NotImplementedError("SPEC-05: verify citations against retrieved chunks")
