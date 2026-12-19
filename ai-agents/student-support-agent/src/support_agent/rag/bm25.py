"""Okapi BM25 keyword scoring. See SPEC-05."""

from __future__ import annotations

import math
from collections import Counter

from support_agent.rag.text import tokenize


class BM25Index:
    """Score documents against a query with Okapi BM25.

    Use `support_agent.rag.text.tokenize` for both documents and queries.
    """

    def __init__(self, documents: list[str], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._num_docs = len(documents)
        self._term_freqs: list[Counter[str]] = []
        self._doc_lens: list[int] = []
        df: Counter[str] = Counter()

        for doc in documents:
            tokens = tokenize(doc)
            tf = Counter(tokens)
            self._term_freqs.append(tf)
            self._doc_lens.append(len(tokens))
            for term in tf:
                df[term] += 1

        self._avg_len = (sum(self._doc_lens) / self._num_docs) if self._num_docs else 0.0
        self._idf: dict[str, float] = {
            term: math.log(1.0 + (self._num_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def scores(self, query: str) -> list[float]:
        """Return one score per document, in the order the documents were given."""
        if not self._num_docs:
            return []
        query_terms = tokenize(query)
        if not query_terms or self._avg_len == 0.0:
            return [0.0] * self._num_docs

        results: list[float] = []
        for tf, doc_len in zip(self._term_freqs, self._doc_lens, strict=True):
            denom_norm = self.k1 * (1.0 - self.b + self.b * (doc_len / self._avg_len))
            total = 0.0
            for term in query_terms:
                idf = self._idf.get(term)
                if idf is None:
                    continue
                freq = tf.get(term, 0)
                if freq == 0:
                    continue
                total += idf * freq * (self.k1 + 1.0) / (freq + denom_norm)
            results.append(total)
        return results
