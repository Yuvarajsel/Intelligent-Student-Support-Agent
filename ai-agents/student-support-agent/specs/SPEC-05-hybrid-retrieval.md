# SPEC-05: Hybrid retrieval and grounded citations

| | |
|---|---|
| Type | Feature |
| Level | Hard |
| Area | RAG and grounding |
| Tests | `tests/test_spec_05_hybrid_retrieval.py` |
| Start in | `rag/bm25.py`, `rag/retriever.py`, `guardrails/grounding.py`, `agent_loop/loop.py` |

## Problem

The vector retriever always returns `top_k` chunks, even for *"best biryani near
Coimbatore"*, so the model is handed irrelevant rules and tends to answer
anyway. It also misses exact terms such as form numbers ("Form AC-7"). Models
sometimes cite chunk ids that were never retrieved.

## Required behaviour

**BM25** (`BM25Index`)

1. Tokenise documents and queries with `rag.text.tokenize`.
2. `scores(query)` returns one score per document, in input order, using Okapi BM25:
   - `idf(t) = ln(1 + (N - df + 0.5) / (df + 0.5))`
   - `score = Σ idf(t) · tf · (k1 + 1) / (tf + k1 · (1 - b + b · len / avg_len))`
   with defaults `k1 = 1.5` and `b = 0.75`. Terms that are not in any document add 0.

**Hybrid search** (`HybridRetriever.search`)

3. For each chunk: `score = alpha · max(0, cosine) + (1 - alpha) · bm25 / (bm25 + bm25_scale)`.
4. Drop chunks below `min_score`. An empty query returns `[]`.
5. Keep at most one chunk per section (the highest-scoring one), sort by score
   descending and return at most `top_k`.
6. Switch the app's default retriever to hybrid (`SUPPORT_AGENT_RETRIEVER` in
   `config.py`) once it works, and record the change in `DESIGN.md`.

**Grounding** (`verify_citations`)

7. Find citations of the form `[source#section:n]` in the final answer.
8. Remove (with their leading space) citations that are not in `allowed_ids`.
9. If the answer had citations and none were valid, replace the whole answer
   with `NOT_FOUND_REPLY` and set `replaced=True`. Answers without citations are
   unchanged.
10. The agent **must** run every final answer through `verify_citations`,
    allowing only the citations returned by `search_policy` in the same turn,
    and add a trace event of type `grounding` with `valid_citations`,
    `invalid_citations` and `replaced`.

## Acceptance criteria

- All tests in `test_spec_05_hybrid_retrieval.py` pass.
- `DESIGN.md` explains how you chose `alpha` and `min_score`. Include three
  queries that should match and two that should not, with their scores.
