"""Unit tests for Langfuse Hierarchical Tree Tracing in Scholarly Literature Search."""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api import app
from api.adapters.scholarly_search_adapter import ScholarlySearchAdapter
from api.db.models.user import UserModel
from api.deps import get_current_user, get_scholarly_search_port
from api.services.ai_tracing_service import (
    AITracingService,
    _active_trace_context,
    pseudonymize_user_id,
)
from core.ports.scholarly_search import IScholarlySearchPort, ScholarlyPaperSearchResult
from httpx import ASGITransport, AsyncClient


class SpySpan:
    """Spy span context manager capturing hierarchical observation calls."""

    def __init__(
        self,
        name: str,
        initial_input: dict | None = None,
        initial_output: dict | None = None,
        metadata: dict | None = None,
        session_id: str | None = None,
        user_id: str | None = None,
        context: dict | None = None,
    ):
        self.name = name
        self.input_data = initial_input
        self.output_data = initial_output
        self.metadata = metadata or {}
        self.session_id = session_id
        self.user_id = user_id
        self.context = context
        self.entered = False
        self.exited = False
        self.extra = {}
        self._token = None

    def __enter__(self):
        self.entered = True
        if self.context is not None:
            self._token = _active_trace_context.set(self.context)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._token is not None:
            _active_trace_context.reset(self._token)
            self._token = None
        self.exited = True
        return False

    async def __aenter__(self):
        return self.__enter__()

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        return self.__exit__(exc_type, exc_val, exc_tb)

    def set_input(self, input_data: dict):
        self.input_data = input_data

    def set_output(self, output_data: dict):
        self.output_data = output_data

    def set_metadata(self, metadata: dict):
        self.metadata.update(metadata)

    def update(self, **kwargs):
        if "input" in kwargs and kwargs["input"] is not None:
            self.input_data = kwargs["input"]
        if "output" in kwargs and kwargs["output"] is not None:
            self.output_data = kwargs["output"]
        if "metadata" in kwargs and kwargs["metadata"] is not None:
            self.metadata.update(kwargs["metadata"])


class SpyAITracingService:
    """Spy implementation of AITracingService capturing traces and spans."""

    def __init__(self):
        self.traces: list[SpySpan] = []
        self.spans: list[SpySpan] = []

    def trace(
        self,
        name: str,
        session_id: str | None = None,
        user_id: str | None = None,
        metadata: dict | None = None,
        input: dict | None = None,
        output: dict | None = None,
        **kwargs,
    ) -> SpySpan:
        hashed_user = pseudonymize_user_id(user_id) if user_id else None
        ctx = {
            "session_id": str(session_id) if session_id else None,
            "user_id": hashed_user,
            "tags": kwargs.get("tags"),
            "trace_name": name,
        }
        span = SpySpan(
            name=name,
            initial_input=input,
            initial_output=output,
            metadata=metadata,
            session_id=str(session_id) if session_id else None,
            user_id=hashed_user,
            context=ctx,
        )
        span.extra = kwargs
        self.traces.append(span)
        return span

    def span(
        self,
        name: str,
        input: dict | None = None,
        output: dict | None = None,
        metadata: dict | None = None,
        session_id: str | None = None,
        user_id: str | None = None,
        **kwargs,
    ) -> SpySpan:
        active = _active_trace_context.get()
        inherited_session = (
            str(session_id) if session_id else (active.get("session_id") if active else None)
        )
        inherited_user = str(user_id) if user_id else (active.get("user_id") if active else None)
        span = SpySpan(
            name=name,
            initial_input=input,
            initial_output=output,
            metadata=metadata,
            session_id=inherited_session,
            user_id=inherited_user,
        )
        span.extra = kwargs
        self.spans.append(span)
        return span


@pytest.mark.asyncio
async def test_ai_tracing_contextvars_propagation_to_all_child_observation_types():
    """Verify root trace contextvars propagate session_id and user_id to all child observations."""
    mock_client = MagicMock()
    mock_cm = MagicMock()
    mock_raw_span = MagicMock()
    mock_otel_span = MagicMock()
    mock_otel_span.is_recording.return_value = True
    mock_raw_span._otel_span = mock_otel_span
    mock_cm.__enter__.return_value = mock_raw_span
    mock_cm.__exit__.return_value = False
    mock_client.start_as_current_observation.return_value = mock_cm

    service = AITracingService(enabled=True)
    service.client = mock_client

    test_session = "test-session-123"
    test_user = "user-456"
    expected_user = pseudonymize_user_id(test_user)

    with service.trace(name="root_chain", session_id=test_session, user_id=test_user) as root:
        assert root.session_id == test_session
        assert root.user_id == expected_user

        # 1. Plain span
        with service.span(name="nested_span") as s:
            assert s.session_id == test_session
            assert s.user_id == expected_user

        # 2. Retriever observation
        with service.retriever(name="nested_retriever") as r:
            assert r.session_id == test_session
            assert r.user_id == expected_user

        # 3. Guardrail observation
        with service.guardrail(name="nested_guardrail") as g:
            assert g.session_id == test_session
            assert g.user_id == expected_user

        # 4. Tool observation
        with service.tool(name="nested_tool") as t:
            assert t.session_id == test_session
            assert t.user_id == expected_user

        # 5. Generation observation
        with service.generation(name="nested_generation", model="gpt-4o") as gen:
            assert gen.session_id == test_session
            assert gen.user_id == expected_user

    # After exiting root trace, active context must be None
    assert _active_trace_context.get() is None


def test_noop_tracing_contextvars_propagation():
    """Verify NoOpTraceSpan propagates contextvars even when Langfuse client is disabled."""
    service = AITracingService(enabled=False)
    test_session = "test-session-noop"
    test_user = "user-noop"
    expected_user = pseudonymize_user_id(test_user)

    with service.trace(name="noop_root", session_id=test_session, user_id=test_user) as root:
        assert root.session_id == test_session
        assert root.user_id == expected_user

        with service.span(name="noop_child") as child:
            assert child.session_id == test_session
            assert child.user_id == expected_user

        with service.retriever(name="noop_retriever") as ret:
            assert ret.session_id == test_session
            assert ret.user_id == expected_user

        with service.guardrail(name="noop_guardrail") as grd:
            assert grd.session_id == test_session
            assert grd.user_id == expected_user

        with service.tool(name="noop_tool") as tl:
            assert tl.session_id == test_session
            assert tl.user_id == expected_user

        with service.generation(name="noop_generation") as gn:
            assert gn.session_id == test_session
            assert gn.user_id == expected_user

    assert _active_trace_context.get() is None


@pytest.mark.asyncio
async def test_discovery_search_creates_langfuse_tree_with_all_spans(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test 1: Verify trace('discovery_search') and 4 child spans inherit session and log I/O."""
    spy_tracing = SpyAITracingService()
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, ai_tracing=spy_tracing)

    sample_exa_papers = [
        ScholarlyPaperSearchResult(
            title="Neural Architecture Search Survey",
            authors=["Alice Smith", "Bob Jones"],
            publication_year=2023,
            venue="IEEE TPAMI",
            doi="10.1109/TPAMI.2023.123456",
            arxiv_id=None,
            abstract="Comprehensive neural search survey.",
            access_status="open_access_pdf",
            pdf_url="https://example.com/paper.pdf",
            is_peer_reviewed=True,
        )
    ]
    sample_arxiv_papers = [
        ScholarlyPaperSearchResult(
            title="Denoising Diffusion Probabilistic Models",
            authors=["Jonathan Ho"],
            publication_year=2020,
            venue="arXiv",
            doi="10.48550/arXiv.2006.11239",
            arxiv_id="2006.11239",
            abstract="Diffusion models for image synthesis.",
            access_status="open_access_pdf",
            pdf_url="https://arxiv.org/pdf/2006.11239.pdf",
            is_peer_reviewed=False,
        )
    ]

    async def mock_search_exa(*args, **kwargs):
        return sample_exa_papers

    def mock_parse_arxiv_atom(*args, **kwargs):
        return sample_arxiv_papers

    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)
    monkeypatch.setattr(adapter, "_parse_arxiv_atom", mock_parse_arxiv_atom)

    class MockHttpxResponse:
        status_code = 200
        text = "<feed></feed>"

    async def mock_get(*args, **kwargs):
        return MockHttpxResponse()

    monkeypatch.setattr("httpx.AsyncClient.get", mock_get)

    raw_user_id = uuid4()
    test_session_id = "test-session-scholarly-777"
    results = await adapter.search(
        query="diffusion models for image generation",
        limit=5,
        is_peer_reviewed_only=False,
        user_id=raw_user_id,
        session_id=test_session_id,
    )

    # 1. Verify root trace
    assert len(spy_tracing.traces) == 1
    root_trace = spy_tracing.traces[0]
    assert root_trace.name == "discovery_search"
    assert root_trace.entered is True
    assert root_trace.exited is True
    assert root_trace.session_id == test_session_id
    assert root_trace.user_id == pseudonymize_user_id(raw_user_id)
    assert root_trace.metadata.get("limit") == 5
    assert root_trace.metadata.get("is_peer_reviewed_only") is False

    # Check root trace input contains raw_query and normalized_query
    assert root_trace.input_data.get("raw_query") == "diffusion models for image generation"
    assert "normalized_query" in root_trace.input_data

    # Check root trace output contains total_results and papers summary
    assert root_trace.output_data["total_results"] == len(results)
    assert len(root_trace.output_data["papers"]) == len(results)
    assert root_trace.output_data["papers"][0]["title"] == "Neural Architecture Search Survey"
    assert "tier" in root_trace.output_data["papers"][0]
    assert root_trace.output_data["papers"][0]["pdf_url"] == "https://example.com/paper.pdf"

    # 2. Verify 4 child spans created in exact sequence and all inherited session_id
    span_names = [s.name for s in spy_tracing.spans]
    assert span_names == [
        "query_decomposition",
        "exa_neural_search",
        "arxiv_api_search",
        "academic_rank_fusion",
    ]

    for child_span in spy_tracing.spans:
        assert child_span.session_id == test_session_id

    # Node 1 Span: query_decomposition
    s1 = spy_tracing.spans[0]
    assert s1.input_data == {"raw_query": "diffusion models for image generation"}
    assert s1.output_data["intent"] == "keyword_search"
    assert s1.output_data["identifier"] is None
    assert "diffusion" in s1.output_data["sub_topics"]
    assert "normalized_query" in s1.output_data

    # Node 2 Span: exa_neural_search
    s2 = spy_tracing.spans[1]
    assert s2.input_data == {
        "semantic_query": s1.output_data["semantic_query"],
        "limit": 5,
    }
    assert s2.output_data["count"] == 1
    assert s2.output_data["papers"][0]["title"] == "Neural Architecture Search Survey"
    assert s2.output_data["papers"][0]["doi"] == "10.1109/TPAMI.2023.123456"
    assert s2.output_data["papers"][0]["is_peer_reviewed"] is True

    # Node 3 Span: arxiv_api_search
    s3 = spy_tracing.spans[2]
    assert s3.input_data == {
        "query": s1.output_data["boolean_arxiv_query"],
        "limit": 5,
    }
    assert s3.output_data["count"] == 1
    assert s3.output_data["papers"][0]["title"] == "Denoising Diffusion Probabilistic Models"
    assert s3.output_data["papers"][0]["arxiv_id"] == "2006.11239"

    # Node 4 Span: academic_rank_fusion
    s4 = spy_tracing.spans[3]
    assert s4.input_data["candidate_count"] >= 2
    assert s4.input_data["is_peer_reviewed_only"] is False
    assert s4.output_data["final_count"] == len(results)
    assert s4.output_data["peer_reviewed_count"] == 1
    # Peer-reviewed paper must rank first
    assert results[0].title == "Neural Architecture Search Survey"


@pytest.mark.asyncio
async def test_direct_identifier_lookup_traces_cleanly():
    """Test 2: Search by arXiv ID creates query_decomposition and direct_identifier_lookup span."""
    spy_tracing = SpyAITracingService()
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, ai_tracing=spy_tracing)

    raw_user_id = "user-test-777"
    results = await adapter.search(
        query="2305.18290",
        limit=5,
        user_id=raw_user_id,
    )
    assert len(results) >= 1

    # 1. Verify Root Trace
    assert len(spy_tracing.traces) == 1
    root = spy_tracing.traces[0]
    assert root.name == "discovery_search"
    assert root.user_id == pseudonymize_user_id(raw_user_id)
    assert root.input_data.get("raw_query") == "2305.18290"
    assert "normalized_query" in root.input_data
    assert root.output_data["total_results"] == len(results)
    assert len(root.output_data["papers"]) == len(results)

    # 2. Verify Spans
    span_names = [s.name for s in spy_tracing.spans]
    assert "query_decomposition" in span_names
    assert "direct_identifier_lookup" in span_names
    assert "academic_rank_fusion" in span_names
    # Exa and arXiv keyword search should not be called for direct identifier lookup
    assert "exa_neural_search" not in span_names

    # Check query_decomposition output
    decomp_span = spy_tracing.spans[0]
    assert decomp_span.output_data["intent"] == "arxiv_lookup"
    assert decomp_span.output_data["identifier"] == "2305.18290"

    # Check direct_identifier_lookup span
    id_span = spy_tracing.spans[1]
    assert id_span.input_data == {"intent": "arxiv_lookup", "identifier": "2305.18290"}
    assert id_span.output_data["count"] >= 1
    assert any("Direct Preference Optimization" in title for title in id_span.output_data["papers"])

    # Check fusion output
    fusion_span = spy_tracing.spans[2]
    assert fusion_span.output_data["final_count"] >= 1


@pytest.mark.asyncio
async def test_discovery_endpoint_injects_user_into_tracing():
    """Test 3: POST /api/v1/discovery/search propagates user_id into search_port.search."""
    mock_search_port = AsyncMock(spec=IScholarlySearchPort)
    mock_search_port.search.return_value = [
        ScholarlyPaperSearchResult(
            title="Sample Tracing Paper",
            authors=["Jane Doe"],
            publication_year=2024,
            venue="NeurIPS",
            doi="10.1109/CVPR.2016.90",
            arxiv_id=None,
            abstract="Sample abstract",
            access_status="abstract_only",
            pdf_url=None,
            is_peer_reviewed=True,
        )
    ]

    test_user_id = uuid4()
    test_session_id = uuid4()
    mock_user = UserModel(
        id=test_user_id,
        email="researcher@university.edu",
        full_name="Dr. Scholar",
        hashed_password="hash",
    )

    app.dependency_overrides[get_scholarly_search_port] = lambda: mock_search_port
    app.dependency_overrides[get_current_user] = lambda: mock_user

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/discovery/search",
                json={
                    "query": "Quantum Error Correction",
                    "limit": 10,
                    "is_peer_reviewed_only": True,
                    "session_id": str(test_session_id),
                },
            )
            assert resp.status_code == 200
            data = resp.json()["data"]
            assert len(data) == 1
            assert data[0]["title"] == "Sample Tracing Paper"

            # Verify mock_search_port.search was called with user_id=test_user_id and session_id=test_session_id
            mock_search_port.search.assert_awaited_once()
            call_kwargs = mock_search_port.search.await_args.kwargs
            call_args = mock_search_port.search.await_args.args

            # Check clean_query, limit, is_peer_reviewed_only, user_id, session_id
            query_passed = call_kwargs.get("query") or (call_args[0] if call_args else None)
            assert query_passed == "Quantum Error Correction"
            assert call_kwargs.get("limit") == 10
            assert call_kwargs.get("is_peer_reviewed_only") is True
            assert call_kwargs.get("user_id") == test_user_id
            assert call_kwargs.get("session_id") == test_session_id
    finally:
        app.dependency_overrides.clear()
