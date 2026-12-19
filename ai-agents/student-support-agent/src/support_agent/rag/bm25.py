"""Okapi BM25 keyword scoring. See SPEC-05."""

from __future__ import annotations


class BM25Index:
    """Score documents against a query with Okapi BM25.

    Use `support_agent.rag.text.tokenize` for both documents and queries.
    """

    def __init__(self, documents: list[str], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        raise NotImplementedError("SPEC-05: build the BM25 index")

    def scores(self, query: str) -> list[float]:
        """Return one score per document, in the order the documents were given."""
        raise NotImplementedError("SPEC-05: score documents with BM25")
