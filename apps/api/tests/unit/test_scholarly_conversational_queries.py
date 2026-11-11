"""Unit tests for scholarly conversational query normalization and RAG landmark literature."""

import pytest
from api.adapters.scholarly_search_adapter import ScholarlySearchAdapter
from api.services.query_decomposer import DecomposedQuery, QueryDecomposer


def test_query_decomposer_conversational_english():
    raw_query = 'Find all the papers about "RAG" and "Graph RAG" for me'
    res = QueryDecomposer.decompose(raw_query)

    assert isinstance(res, DecomposedQuery)
    assert res.intent == "keyword_search"
    assert res.normalized_query == '"RAG" and "Graph RAG"'
    assert "find" not in res.sub_topics
    assert "paper" not in res.sub_topics
    assert "papers" not in res.sub_topics
    assert "rag" in res.sub_topics
    assert "graph" in res.sub_topics
    assert 'ti:"' in res.boolean_arxiv_query
    assert "RAG" in res.boolean_arxiv_query


def test_query_decomposer_conversational_vietnamese():
    raw_query = 'Tìm tất cả bài báo về "RAG" và "Graph RAG" cho tôi'
    res = QueryDecomposer.decompose(raw_query)

    assert isinstance(res, DecomposedQuery)
    assert res.intent == "keyword_search"
    assert res.normalized_query == '"RAG" and "Graph RAG"'
    assert "rag" in res.sub_topics
    assert "graph" in res.sub_topics


def test_query_decomposer_conversational_retrieval_augmented_generation():
    raw_query = "Search papers on retrieval augmented generation"
    res = QueryDecomposer.decompose(raw_query)

    assert isinstance(res, DecomposedQuery)
    assert res.intent == "keyword_search"
    assert res.normalized_query == "retrieval augmented generation"
    assert "search" not in res.sub_topics
    assert "paper" not in res.sub_topics
    assert "retrieval" in res.sub_topics
    assert "augmented" in res.sub_topics
    assert "generation" in res.sub_topics


def test_is_relevant_result_with_normalized_query():
    norm_query = '"RAG" and "Graph RAG"'
    title_rag = "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"
    title_graph_rag = "From Local to Global: A Graph RAG Approach to Query-Focused Summarization"
    title_physics = (
        "Observation of the rare $B^0_s\\to\\mu^+\\mu^-$ decay from the combined "
        "analysis of CMS and LHCb data"
    )

    assert ScholarlySearchAdapter._is_relevant_result(norm_query, title_rag) is True
    assert ScholarlySearchAdapter._is_relevant_result(norm_query, title_graph_rag) is True
    assert ScholarlySearchAdapter._is_relevant_result(norm_query, title_physics) is False


@pytest.mark.asyncio
async def test_scholarly_search_conversational_rag_papers():
    raw_query = 'Find all the papers about "RAG" and "Graph RAG" for me'
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="mock-key")
    results = await adapter.search(raw_query, limit=10)

    titles = [p.title for p in results]
    assert "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" in titles
    assert "From Local to Global: A Graph RAG Approach to Query-Focused Summarization" in titles

    rag_paper = next(p for p in results if "Retrieval-Augmented" in p.title)
    assert ScholarlySearchAdapter._get_tier(rag_paper) == 1
    assert rag_paper.pdf_url == "https://arxiv.org/pdf/2005.11401.pdf"
    assert rag_paper.arxiv_id == "2005.11401"
    assert rag_paper.venue == "NeurIPS 2020"
    assert rag_paper.is_peer_reviewed is True

    graph_rag_paper = next(p for p in results if "Graph RAG" in p.title)
    assert ScholarlySearchAdapter._get_tier(graph_rag_paper) == 3
    assert graph_rag_paper.pdf_url == "https://arxiv.org/pdf/2404.16130.pdf"
    assert graph_rag_paper.arxiv_id == "2404.16130"
    assert graph_rag_paper.access_status == "open_access_pdf"


@pytest.mark.asyncio
async def test_scholarly_search_vietnamese_conversational_rag_papers():
    raw_query = 'Tìm tất cả bài báo về "RAG" và "Graph RAG" cho tôi'
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="mock-key")
    results = await adapter.search(raw_query, limit=10)

    titles = [p.title for p in results]
    assert "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" in titles
    assert "From Local to Global: A Graph RAG Approach to Query-Focused Summarization" in titles
