"""SPEC-05: keyword + vector retrieval, a relevance threshold and grounded citations."""

from __future__ import annotations

import json
import math

from helpers import RAVI

from support_agent.guardrails.grounding import NOT_FOUND_REPLY, verify_citations
from support_agent.llm.scripted import reply, tool_calls
from support_agent.rag.bm25 import BM25Index
from support_agent.rag.embedder import HashingEmbedder
from support_agent.rag.retriever import HybridRetriever
from support_agent.rag.text import tokenize

DOCS = [
    "Hall tickets are withheld when fee dues are outstanding.",
    "Attendance must be at least 75 percent in every course.",
    "Lab records must be signed by the course faculty before submission to the lab.",
    "Fee receipts are available on the portal. Fee payments use the portal.",
]


# ----------------------------------------------------------------------------- BM25


def test_bm25_scores_one_value_per_document() -> None:
    scores = BM25Index(DOCS).scores("hall ticket withheld")
    assert len(scores) == len(DOCS)
    assert scores.index(max(scores)) == 0


def test_bm25_gives_zero_when_no_query_term_matches() -> None:
    assert BM25Index(DOCS).scores("biryani coimbatore") == [0.0] * len(DOCS)


def test_bm25_matches_the_standard_formula() -> None:
    index = BM25Index(DOCS, k1=1.5, b=0.75)
    # "attendance" appears once, in document 1 only.
    n, df = len(DOCS), 1
    idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
    lengths = [len(tokenize(d)) for d in DOCS]
    avg = sum(lengths) / n
    expected = idf * (1 * 2.5) / (1 + 1.5 * (1 - 0.75 + 0.75 * lengths[1] / avg))
    assert math.isclose(index.scores("attendance")[1], expected, rel_tol=1e-6)


def test_bm25_rare_terms_outweigh_common_ones() -> None:
    # "fee" is in two documents (one of them twice); "signed" is in only one.
    scores = BM25Index(DOCS).scores("fee signed")
    assert scores[2] > scores[3]


# --------------------------------------------------------------------------- hybrid


def test_hybrid_ranks_exact_keywords_first(chunks) -> None:
    results = HybridRetriever(chunks, HashingEmbedder()).search("Form AC-7", top_k=3)
    assert results[0].chunk.section_id == "academic_regulations#3-condonation-of-attendance"


def test_hybrid_scores_are_normalised_and_sorted(chunks) -> None:
    results = HybridRetriever(chunks, HashingEmbedder()).search("lab record deadline", top_k=5)
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert len(results) <= 5


def test_hybrid_returns_nothing_for_off_topic_questions(chunks) -> None:
    retriever = HybridRetriever(chunks, HashingEmbedder())
    assert retriever.search("best biryani near Coimbatore bus stand", top_k=3) == []
    assert retriever.search("", top_k=3) == []


def test_hybrid_returns_at_most_one_chunk_per_section(chunks) -> None:
    results = HybridRetriever(chunks, HashingEmbedder()).search(
        "attendance condonation percentage", top_k=5
    )
    section_ids = [r.chunk.section_id for r in results]
    assert len(section_ids) == len(set(section_ids))


# ------------------------------------------------------------------------ grounding


def test_verify_citations_keeps_valid_and_strips_invalid() -> None:
    answer = (
        "You need 75% attendance [academic_regulations#2-attendance-requirements:0]. "
        "The fine is Rs. 50 [fee_policy#9-made-up:0]."
    )
    result = verify_citations(answer, {"academic_regulations#2-attendance-requirements:0"})

    assert result.valid_citations == ["academic_regulations#2-attendance-requirements:0"]
    assert result.invalid_citations == ["fee_policy#9-made-up:0"]
    assert "[fee_policy#9-made-up:0]" not in result.answer
    assert "[academic_regulations#2-attendance-requirements:0]" in result.answer
    assert result.replaced is False


def test_verify_citations_replaces_answers_with_only_invented_citations() -> None:
    result = verify_citations("The late fee is Rs. 50 [fee_policy#2-late-fee:7].", set())
    assert result.replaced is True
    assert result.answer == NOT_FOUND_REPLY


def test_answers_without_citations_are_left_alone() -> None:
    result = verify_citations("Your exam is on 15 December.", set())
    assert result.answer == "Your exam is on 15 December."
    assert result.replaced is False


def test_agent_strips_citations_it_did_not_retrieve(make_app, chunks) -> None:
    retrieved: list[str] = []

    def answer(system, messages, tools):  # type: ignore[no-untyped-def]
        results = json.loads(messages[-1]["content"])["data"]["results"]
        retrieved.append(results[0]["citation"])
        fake = "[academic_regulations#9-waivers:0]"
        return reply(f"You need 75% [{retrieved[0]}] or a waiver {fake}.")

    app, _ = make_app([
        tool_calls(("search_policy", {"query": "minimum attendance requirement"})),
        answer,
    ], retriever=HybridRetriever(chunks, HashingEmbedder()))
    session = app.agent.new_session(RAVI)

    result = app.agent.run_turn(session, "What is the attendance rule?")

    assert "[academic_regulations#9-waivers:0]" not in result.reply
    assert f"[{retrieved[0]}]" in result.reply
    grounding = [e for e in app.tracer.records[-1]["events"] if e["type"] == "grounding"]
    assert grounding and grounding[0]["invalid_citations"] == ["academic_regulations#9-waivers:0"]
