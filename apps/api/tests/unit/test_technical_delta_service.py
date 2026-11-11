"""Unit tests for TechnicalDeltaService and /api/v1/graph/documents/{id}/technical-delta endpoint."""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.graph import GraphEdgeModel, GraphNodeModel
from api.db.models.user import UserModel
from api.db.session import get_db
from api.deps import get_current_user, get_technical_delta_service
from api.main import app
from api.services.technical_delta_service import TechnicalDeltaService
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_get_or_generate_technical_delta():
    """Verify fast path returns cached technical delta directly without LLM call."""
    service = TechnicalDeltaService()
    mock_doc = AsyncMock()
    mock_doc.id = "86e50ea5-fb9b-4aff-a1ae-319857e6c8a4"
    mock_doc.title = "Attention Is All You Need"
    mock_doc.parsed_metadata = {
        "technical_delta": {
            "inherited_foundation": "Encoder-decoder recurrence",
            "breakthrough_delta": "Multi-head self-attention without recurrence",
            "unsolved_bottleneck": "O(N^2) memory complexity",
        }
    }
    mock_doc.authors = ["Ashish Vaswani", "Noam Shazeer"]
    mock_doc.publication_year = 2017

    result = await service.get_technical_delta_for_document(mock_doc, db=AsyncMock())
    assert (
        result["technical_delta"]["breakthrough_delta"]
        == "Multi-head self-attention without recurrence"
    )
    assert result["publication_year"] == 2017
    assert result["ancestors"] == []
    assert result["descendants"] == []


@pytest.mark.asyncio
async def test_fast_path_latency_budget():
    """Verify cached technical delta extraction completes well within 10ms budget."""
    service = TechnicalDeltaService()
    mock_doc = MagicMock()
    mock_doc.id = uuid4()
    mock_doc.title = "Fast Test Paper"
    mock_doc.authors = ["Author A"]
    mock_doc.publication_year = 2024
    mock_doc.parsed_metadata = {
        "technical_delta": {
            "inherited_foundation": "Base transformer",
            "breakthrough_delta": "Linear attention mechanism",
            "unsolved_bottleneck": "Quality degradation on needle-in-haystack",
        }
    }

    t0 = time.perf_counter()
    res = await service.get_technical_delta_for_document(mock_doc, db=None)
    duration_ms = (time.perf_counter() - t0) * 1000.0

    assert duration_ms < 10.0, f"Expected < 10ms, took {duration_ms:.2f}ms"
    assert res["technical_delta"]["breakthrough_delta"] == "Linear attention mechanism"


@pytest.mark.asyncio
async def test_lazy_path_llm_extraction_and_commit():
    """Verify lazy path calls canonical gpt-6-luna and commits to database."""
    mock_openai = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = (
        '{"inherited_foundation": "Standard auto-regressive decoding", '
        '"breakthrough_delta": "Speculative decoding with draft verification", '
        '"unsolved_bottleneck": "Memory footprint of draft model"}'
    )
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_openai.chat.completions.create = AsyncMock(return_value=mock_response)

    service = TechnicalDeltaService(openai_client=mock_openai)
    mock_db = AsyncMock()

    doc = DocumentModel(
        id=uuid4(),
        user_id=uuid4(),
        filename="speculative_decoding.pdf",
        title="Fast Inference with Speculative Decoding",
        authors=["Charlie Chen"],
        publication_year=2023,
        file_size_bytes=1024,
        content_hash="hash123",
        parsed_metadata={
            "abstract": "We present speculative decoding to accelerate LLM inference."
        },
    )

    result = await service.get_technical_delta_for_document(doc, db=mock_db)

    # 1. OpenAI was called with gpt-6-luna
    mock_openai.chat.completions.create.assert_awaited_once()
    call_kwargs = mock_openai.chat.completions.create.call_args.kwargs
    assert call_kwargs["model"] == "gpt-6-luna"
    assert "response_format" in call_kwargs

    # 2. Result parsed correctly
    assert result["technical_delta"]["inherited_foundation"] == "Standard auto-regressive decoding"
    assert (
        result["technical_delta"]["breakthrough_delta"]
        == "Speculative decoding with draft verification"
    )
    assert result["technical_delta"]["unsolved_bottleneck"] == "Memory footprint of draft model"

    # 3. Document parsed_metadata updated and db.commit() called
    assert "technical_delta" in doc.parsed_metadata
    assert (
        doc.parsed_metadata["technical_delta"]["breakthrough_delta"]
        == "Speculative decoding with draft verification"
    )
    mock_db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_lazy_path_fallback_when_llm_fails():
    """Verify service falls back gracefully to deterministic heuristic when LLM call errors."""
    mock_openai = MagicMock()
    mock_openai.chat.completions.create = AsyncMock(side_effect=RuntimeError("OpenAI API Down"))

    service = TechnicalDeltaService(openai_client=mock_openai)
    mock_db = AsyncMock()

    doc = DocumentModel(
        id=uuid4(),
        user_id=uuid4(),
        filename="resilient_paper.pdf",
        title="Resilient Systems Under Faults",
        authors=["Alice Bob"],
        publication_year=2024,
        file_size_bytes=2048,
        content_hash="hash456",
        parsed_metadata={},
    )

    result = await service.get_technical_delta_for_document(doc, db=mock_db)

    # Fallback delta is generated without raising exception
    assert "Resilient Systems Under Faults" in result["technical_delta"]["inherited_foundation"]
    assert "Resilient Systems Under Faults" in result["technical_delta"]["breakthrough_delta"]
    assert "asymptotic complexity" in result["technical_delta"]["unsolved_bottleneck"]
    # Persisted to DB
    assert doc.parsed_metadata["technical_delta"] is not None
    mock_db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_1hop_lineage_ancestors_and_descendants():
    """Verify 1-hop inbound edges resolve as ancestors and outbound as descendants."""
    doc_id = uuid4()
    doc_user_id = uuid4()
    ancestor_doc_id = uuid4()
    descendant_doc_id = uuid4()

    this_node_id = uuid4()
    ancestor_node_id = uuid4()
    descendant_node_id = uuid4()

    # Outbound edge: this_node -> ancestor_node (Attention cites Bahdanau => EXTENDS)
    outbound_edge = GraphEdgeModel(
        id=uuid4(),
        user_id=doc_user_id,
        source_node_id=this_node_id,
        target_node_id=ancestor_node_id,
        edge_type="EXTENDS",
    )
    # Inbound edge: descendant_node -> this_node (FlashAttention cites Attention => SOLVES)
    inbound_edge = GraphEdgeModel(
        id=uuid4(),
        user_id=doc_user_id,
        source_node_id=descendant_node_id,
        target_node_id=this_node_id,
        edge_type="SOLVES",
    )

    this_node = GraphNodeModel(
        id=this_node_id,
        user_id=doc_user_id,
        document_id=doc_id,
        node_type="Paper",
        canonical_name="Attention Is All You Need",
        display_name="Attention Is All You Need",
    )
    ancestor_node = GraphNodeModel(
        id=ancestor_node_id,
        user_id=doc_user_id,
        document_id=ancestor_doc_id,
        node_type="Paper",
        canonical_name="Neural Machine Translation by Jointly Learning to Align and Translate",
        display_name="Bahdanau Attention",
    )
    descendant_node = GraphNodeModel(
        id=descendant_node_id,
        user_id=doc_user_id,
        document_id=descendant_doc_id,
        node_type="Paper",
        canonical_name="FlashAttention: Fast and Memory-Efficient Exact Attention",
        display_name="FlashAttention",
    )

    ancestor_doc = DocumentModel(
        id=ancestor_doc_id,
        user_id=doc_user_id,
        filename="bahdanau.pdf",
        title="Neural Machine Translation by Jointly Learning to Align and Translate",
        file_size_bytes=100,
        content_hash="h1",
    )
    descendant_doc = DocumentModel(
        id=descendant_doc_id,
        user_id=doc_user_id,
        filename="flash_attention.pdf",
        title="FlashAttention: Fast and Memory-Efficient Exact Attention",
        file_size_bytes=200,
        content_hash="h2",
    )

    doc = DocumentModel(
        id=doc_id,
        user_id=doc_user_id,
        filename="transformer.pdf",
        title="Attention Is All You Need",
        authors=["Vaswani et al."],
        publication_year=2017,
        file_size_bytes=500,
        content_hash="h3",
        parsed_metadata={
            "technical_delta": {
                "inherited_foundation": "Encoder-decoder alignment",
                "breakthrough_delta": "Self-attention",
                "unsolved_bottleneck": "Quadratic memory",
            }
        },
    )

    # Setup mock db query responses
    mock_db = AsyncMock()

    class MockResult:
        def __init__(self, data):
            self._data = data

        def scalars(self):
            return self

        def all(self):
            return self._data

    call_count = 0

    async def mock_execute(stmt):
        nonlocal call_count
        call_count += 1
        stmt_str = str(stmt).lower()
        if "where graph_nodes.id in" in stmt_str:
            # Adjacent nodes query
            return MockResult([ancestor_node, descendant_node])
        elif "where documents.id in" in stmt_str:
            # Documents query
            return MockResult([ancestor_doc, descendant_doc])
        elif "where graph_edges.source_node_id in" in stmt_str:
            # Outbound edges query (Ancestors: this -> target)
            return MockResult([outbound_edge])
        elif "where graph_edges.target_node_id in" in stmt_str:
            # Inbound edges query (Descendants: source -> this)
            return MockResult([inbound_edge])
        elif "from graph_nodes" in stmt_str:
            # First call: find this document's nodes
            return MockResult([this_node.id])
        return MockResult([])

    mock_db.execute = AsyncMock(side_effect=mock_execute)

    service = TechnicalDeltaService()
    result = await service.get_technical_delta_for_document(doc, db=mock_db)

    assert len(result["ancestors"]) == 1
    assert result["ancestors"][0]["id"] == str(ancestor_doc_id)
    assert (
        result["ancestors"][0]["title"]
        == "Neural Machine Translation by Jointly Learning to Align and Translate"
    )
    assert result["ancestors"][0]["relation"] == "EXTENDS"

    assert len(result["descendants"]) == 1
    assert result["descendants"][0]["id"] == str(descendant_doc_id)
    assert (
        result["descendants"][0]["title"]
        == "FlashAttention: Fast and Memory-Efficient Exact Attention"
    )
    assert result["descendants"][0]["relation"] == "SOLVES"


@pytest.mark.asyncio
async def test_technical_delta_endpoint_authenticated():
    """Verify GET /api/v1/graph/documents/{document_id}/technical-delta returns 200 and schema."""
    user_id = uuid4()
    doc_id = uuid4()

    mock_user = UserModel(id=user_id, email="scholar@example.com", hashed_password="pw")
    mock_doc = DocumentModel(
        id=doc_id,
        user_id=user_id,
        filename="attention.pdf",
        title="Attention Is All You Need",
        authors=["Ashish Vaswani", "Noam Shazeer"],
        publication_year=2017,
        file_size_bytes=1000,
        content_hash="hash_att",
        parsed_metadata={
            "technical_delta": {
                "inherited_foundation": "Recurrent seq2seq models",
                "breakthrough_delta": "Pure multi-head self-attention",
                "unsolved_bottleneck": "O(N^2) memory complexity",
            }
        },
    )

    mock_db = AsyncMock()

    class MockScalarResult:
        def scalar_one_or_none(self):
            return mock_doc

        def scalars(self):
            return self

        def all(self):
            return []

    mock_db.execute = AsyncMock(return_value=MockScalarResult())

    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_technical_delta_service] = lambda: TechnicalDeltaService()

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get(f"/api/v1/graph/documents/{doc_id}/technical-delta")

            assert resp.status_code == 200, resp.text
            payload = resp.json()

            assert payload["document_id"] == str(doc_id)
            assert payload["title"] == "Attention Is All You Need"
            assert payload["publication_year"] == 2017
            assert payload["authors"] == ["Ashish Vaswani", "Noam Shazeer"]
            assert (
                payload["technical_delta"]["breakthrough_delta"] == "Pure multi-head self-attention"
            )
            assert payload["technical_delta"]["unsolved_bottleneck"] == "O(N^2) memory complexity"
            assert payload["ancestors"] == []
            assert payload["descendants"] == []
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_technical_delta_endpoint_404():
    """Verify GET /api/v1/graph/documents/{document_id}/technical-delta returns 404 for missing document."""
    user_id = uuid4()
    mock_user = UserModel(id=user_id, email="scholar@example.com", hashed_password="pw")

    mock_db = AsyncMock()

    class MockScalarResult:
        def scalar_one_or_none(self):
            return None

    mock_db.execute = AsyncMock(return_value=MockScalarResult())

    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_technical_delta_service] = lambda: TechnicalDeltaService()

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            missing_id = uuid4()
            resp = await client.get(f"/api/v1/graph/documents/{missing_id}/technical-delta")
            assert resp.status_code == 404
            payload = resp.json()
            assert payload["error"]["message"] == "Document not found"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_lazy_path_empty_llm_content_fallback():
    """Verify empty LLM content triggers ValueError and gracefully falls back."""
    mock_openai = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = ""  # Empty content
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_openai.chat.completions.create = AsyncMock(return_value=mock_response)

    service = TechnicalDeltaService(openai_client=mock_openai)
    mock_db = AsyncMock()

    doc = DocumentModel(
        id=uuid4(),
        user_id=uuid4(),
        filename="empty_llm.pdf",
        title="Empty LLM Response Paper",
        file_size_bytes=1000,
        content_hash="hash_empty",
        parsed_metadata={},
    )

    result = await service.get_technical_delta_for_document(doc, db=mock_db)
    assert "Empty LLM Response Paper" in result["technical_delta"]["inherited_foundation"]
    assert "Empty LLM Response Paper" in result["technical_delta"]["breakthrough_delta"]
    assert doc.parsed_metadata["technical_delta"] is not None
    mock_db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_1hop_lineage_tenant_isolation_filter():
    """Verify _get_lineage strictly queries with user_id to enforce multi-tenant isolation."""
    user_id = uuid4()
    doc_id = uuid4()

    doc = DocumentModel(
        id=doc_id,
        user_id=user_id,
        title="Isolated Paper",
        parsed_metadata={
            "technical_delta": {
                "inherited_foundation": "Prior",
                "breakthrough_delta": "Delta",
                "unsolved_bottleneck": "Bottleneck",
            }
        },
    )

    executed_statements: list[str] = []

    class MockResult:
        def scalars(self):
            return self

        def all(self):
            return []

    async def mock_execute(stmt):
        executed_statements.append(str(stmt))
        return MockResult()

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(side_effect=mock_execute)

    service = TechnicalDeltaService()
    await service.get_technical_delta_for_document(doc, db=mock_db)

    # Verify every query includes user_id filter
    assert len(executed_statements) >= 3
    for s in executed_statements:
        assert "user_id" in s.lower()
