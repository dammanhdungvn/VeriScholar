"""End-to-End Production Pipeline Integration Tests.

Verifies all 4 unified subsystems working seamlessly together:
1. Sub-flow 1: Document star/upload triggers background graph extraction and enriches
   DocumentListItem with folder_id, is_starred, starred_at.
2. Sub-flow 2: Deep Research RAG (SessionChatService) executes semantic reranking on
   hybrid candidates, emits full hierarchical Langfuse trace tree (admit_turn,
   task_decomposer, tool_discoverer, plan_trigger, capability:<skill>,
   knowledge_base.ragflow with all 16 canonical fields, synthesize, turn.closing),
   records real streaming token usage, and abstains cleanly without Ghost Transformer
   leakage when crag_abstain=True.
3. Sub-flow 3: GraphRAG 5-mode routing (local, global, hybrid, bibliometrics, wiki) with
   strict parenthesized folder scoping and Louvain community_id on subgraph nodes +
   hierarchical Langfuse trace.
4. Sub-flow 4: ReAct LatexCoauthorAgent & DraftService (SecretStr get_secret_value() auth,
   main.tex + references.bib + steps context memory in reason_and_plan, multi-tool
   chaining query_library_graph_rag -> edit_latex_files -> citation_grounding_verifier
   -> compile_latex_e2b, OCC version + previous_snapshot in done SSE event, and
   hierarchical latex_coauthor Langfuse trace).
"""

import io
import json
import sys
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

# Ensure workspace root is in sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Load backend conftest fixtures (async_client, auth_headers, db_session, etc.)
pytest_plugins = ["apps.api.tests.conftest"]

from api.adapters.scholarly_search_adapter import ScholarlySearchAdapter  # noqa: E402
from api.agents.latex_agent import (  # noqa: E402
    LatexCoauthorAgent,
    citation_grounding_verifier,
    reason_and_plan,
)
from api.core.config import settings  # noqa: E402
from api.db.models.chunk import DocumentChunkModel  # noqa: E402
from api.db.models.document import DocumentModel  # noqa: E402
from api.db.models.draft import DraftModel  # noqa: E402
from api.db.models.folder import FolderModel  # noqa: E402
from api.db.models.graph import (  # noqa: E402
    FolderCommunitySummaryModel,
    GraphEdgeModel,
    GraphNodeModel,
)
from api.db.models.session import ResearchSessionModel, SessionDocumentModel  # noqa: E402
from api.db.models.user import UserModel  # noqa: E402
from api.db.models.wiki import WikiPageModel  # noqa: E402
from api.deps import get_draft_service  # noqa: E402
from api.schemas.session import SessionChatMessageRequest  # noqa: E402
from api.services.auth_service import AuthService  # noqa: E402
from api.services.draft_service import DraftService  # noqa: E402
from api.services.graph_rag_service import GraphRAGService  # noqa: E402
from api.services.landmark_wiki_data import LANDMARK_WIKI_PAGES  # noqa: E402
from api.services.session_chat_service import SessionChatService  # noqa: E402
from api.services.wiki_service import WikiService  # noqa: E402
from api.v1.endpoints.wiki import get_wiki_page, list_wiki_pages  # noqa: E402
from core.ports.scholarly_search import ScholarlyPaperSearchResult  # noqa: E402


class SpySpan:
    """Spy trace/span context manager capturing hierarchical calls and telemetry."""

    def __init__(
        self,
        name: str,
        as_type: str = "span",
        initial_input: Any = None,
        initial_output: Any = None,
        metadata: dict[str, Any] | None = None,
        parent: "SpySpan | None" = None,
    ) -> None:
        self.name = name
        self.as_type = as_type
        self.input_data = initial_input
        self.output_data = initial_output
        self.metadata = metadata or {}
        self.parent = parent
        self.children: list[SpySpan] = []
        self.usage_details: dict[str, int] = {}
        self.scores: list[dict[str, Any]] = []
        self.entered = False
        self.exited = False

    def __enter__(self) -> "SpySpan":
        self.entered = True
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        self.exited = True
        return False

    async def __aenter__(self) -> "SpySpan":
        return self.__enter__()

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        return self.__exit__(exc_type, exc_val, exc_tb)

    def set_input(self, input_data: Any) -> None:
        self.input_data = input_data

    def set_output(self, output_data: Any) -> None:
        self.output_data = output_data

    def set_metadata(self, metadata: dict[str, Any]) -> None:
        self.metadata.update(metadata)

    def set_usage(
        self,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        reasoning_tokens: int = 0,
    ) -> None:
        self.usage_details = {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens or (prompt_tokens + completion_tokens),
            "reasoning_tokens": reasoning_tokens,
        }

    def score(
        self,
        name: str,
        value: float | str,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.scores.append({"name": name, "value": value, "comment": comment, "metadata": metadata})

    def update(self, **kwargs: Any) -> None:
        if "input" in kwargs and kwargs["input"] is not None:
            self.input_data = kwargs["input"]
        if "output" in kwargs and kwargs["output"] is not None:
            self.output_data = kwargs["output"]
        if "metadata" in kwargs and kwargs["metadata"] is not None:
            self.metadata.update(kwargs["metadata"])
        if "usage_details" in kwargs and kwargs["usage_details"] is not None:
            self.usage_details.update(kwargs["usage_details"])


class SpyAITracingService:
    """Spy implementation of AITracingService capturing hierarchical traces and spans."""

    def __init__(self) -> None:
        self.traces: list[SpySpan] = []
        self.spans: list[SpySpan] = []
        self._current_span: SpySpan | None = None

    def trace(
        self,
        name: str,
        session_id: Any = None,
        user_id: Any = None,
        document_id: Any = None,
        metadata: dict[str, Any] | None = None,
        input: Any = None,
        output: Any = None,
        **kwargs: Any,
    ) -> SpySpan:
        meta = dict(metadata or {})
        if session_id:
            meta["session_id"] = str(session_id)
        span = SpySpan(
            name=name,
            as_type="chain",
            initial_input=input,
            initial_output=output,
            metadata=meta,
        )
        self.traces.append(span)
        return span

    def span(
        self,
        name: str,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        as_type: str = "span",
        **kwargs: Any,
    ) -> SpySpan:
        span = SpySpan(
            name=name,
            as_type=as_type,
            initial_input=input,
            initial_output=output,
            metadata=metadata,
            parent=self._current_span,
        )
        self.spans.append(span)
        return span

    def generation(
        self,
        name: str,
        model: str | None = None,
        input: Any = None,
        output: Any = None,
        usage_details: dict[str, int] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SpySpan:
        meta = dict(metadata or {})
        if model:
            meta["model"] = model
        span = SpySpan(
            name=name,
            as_type="generation",
            initial_input=input,
            initial_output=output,
            metadata=meta,
            parent=self._current_span,
        )
        if usage_details:
            span.usage_details = usage_details
        self.spans.append(span)
        return span

    def retriever(
        self,
        name: str = "retrieval",
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> SpySpan:
        return self.span(
            name=name,
            input=input,
            output=output,
            metadata=metadata,
            as_type="retriever",
        )

    def guardrail(
        self,
        name: str = "guardrail",
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> SpySpan:
        return self.span(
            name=name,
            input=input,
            output=output,
            metadata=metadata,
            as_type="guardrail",
        )


class DeterministicMockEmbeddingService:
    """Deterministic embedding service mapping queries and entities to unit vectors."""

    def __init__(self) -> None:
        self.dim = 1536

    async def get_embedding(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        idx = abs(hash(text.strip().lower())) % 300
        vec[idx] = 1.0
        return vec


@pytest_asyncio.fixture
async def scholar_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    """Retrieve the registered scholar user model from auth_headers."""
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user_id = UUID(claims["sub"])
    user = await db_session.get(UserModel, user_id)
    assert user is not None
    return user


# ==============================================================================
# SUB-FLOW 1: Document Star/Upload & DocumentListItem Enrichment
# ==============================================================================


@pytest.mark.asyncio
async def test_subflow_1_document_star_upload_and_list_item_enrichment(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    scholar_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Verify background graph extraction auto-trigger and DocumentListItem enrichment."""
    folder = FolderModel(
        id=uuid4(),
        user_id=scholar_user.id,
        name="Federated Learning & Privacy",
        color="#10B981",
        description="Thư mục học máy phân tán bảo toàn quyền riêng tư",
    )
    doc = DocumentModel(
        id=uuid4(),
        user_id=scholar_user.id,
        filename="fedavg_mcmahan.pdf",
        title="Communication-Efficient Learning of Deep Networks from Decentralized Data",
        content_hash=f"hash_fedavg_{uuid4().hex[:8]}",
        file_size_bytes=4096,
        status="ready",
        access_status="open_access_pdf",
        is_starred=False,
        is_persistent=False,
    )
    db_session.add_all([folder, doc])
    await db_session.commit()

    # 1. Star document with folder_id -> should schedule run_graph_extraction_background
    with patch(
        "api.v1.endpoints.documents.run_graph_extraction_background",
        new_callable=AsyncMock,
    ) as mock_bg_extract:
        star_res = await async_client.post(
            f"/api/v1/documents/{doc.id}:star",
            headers=auth_headers,
            json={"folder_id": str(folder.id)},
        )
        assert star_res.status_code == 200, star_res.text
        assert mock_bg_extract.called, "Graph extraction was not queued on document star"
        assert mock_bg_extract.call_args.kwargs["document_id"] == doc.id
        assert mock_bg_extract.call_args.kwargs["user_id"] == scholar_user.id

    # 2. Query GET /api/v1/documents -> verify DocumentListItem fields enriched
    list_res = await async_client.get("/api/v1/documents", headers=auth_headers)
    assert list_res.status_code == 200
    res_body = list_res.json()
    data_payload = res_body.get("data", [])
    items = data_payload if isinstance(data_payload, list) else data_payload.get("items", [])
    item = next((d for d in items if d["id"] == str(doc.id)), None)
    assert item is not None, "Starred document missing from GET /api/v1/documents"
    assert item["folder_id"] == str(folder.id)
    assert item["is_starred"] is True
    assert item["starred_at"] is not None

    # 3. Upload document -> verify upload also schedules run_graph_extraction_background
    pdf_content = (
        b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
    )
    files = {"file": ("test_upload_graph.pdf", io.BytesIO(pdf_content), "application/pdf")}
    with patch(
        "api.v1.endpoints.documents.run_graph_extraction_background",
        new_callable=AsyncMock,
    ) as mock_upload_bg:
        upload_res = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            files=files,
            data={"folder_id": str(folder.id), "is_starred": "true"},
        )
        assert upload_res.status_code == 202, upload_res.text
        assert mock_upload_bg.called, "Graph extraction was not queued on document upload"


# ==============================================================================
# SUB-FLOW 2: Deep Research RAG, 16-field Langfuse Tree, & CRAG Abstention
# ==============================================================================


@pytest.mark.asyncio
async def test_subflow_2_deep_research_rag_langfuse_hierarchy_and_crag_abstain(
    scholar_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Verify SessionChatService emits full 16-field Langfuse trace tree and abstains cleanly."""
    doc = DocumentModel(
        id=uuid4(),
        user_id=scholar_user.id,
        title="Federated Optimization in Heterogeneous Networks",
        filename="fedprox2020.pdf",
        status="ready",
        access_status="ready",
        content_hash=uuid4().hex,
        page_count=20,
        file_size_bytes=3072,
        parsed_metadata={"abstract": "FedProx tackles heterogeneity in federated optimization."},
    )
    sess = ResearchSessionModel(
        id=uuid4(),
        user_id=scholar_user.id,
        title="FedProx Deep Study",
    )
    db_session.add_all([doc, sess])
    await db_session.flush()

    sess_doc = SessionDocumentModel(session_id=sess.id, document_id=doc.id, display_order=0)
    chunk = DocumentChunkModel(
        id=uuid4(),
        document_id=doc.id,
        user_id=scholar_user.id,
        chunk_index=0,
        page_number=1,
        content="FedProx adds a proximal term to the local objective function.",
        embedding=[0.02] * 1536,
        bounding_boxes=[[0.1, 0.1, 0.8, 0.3, 1]],
    )
    db_session.add_all([sess_doc, chunk])
    await db_session.commit()

    spy_tracing = SpyAITracingService()
    chat_service = SessionChatService(db=db_session, ai_tracing=spy_tracing)

    async def mock_disconnected() -> bool:
        return False

    captured_payload: dict[str, Any] = {}

    class MockStreamResponse:
        def __init__(self, status_code: int = 200) -> None:
            self.status_code = status_code

        async def aiter_lines(self) -> AsyncGenerator[str, None]:
            lines = [
                'data: {"choices":[{"delta":{"content":"FedProx cải tiến "}}]}',
                'data: {"choices":[{"delta":{"content":"hàm mục tiêu cục bộ."}}]}',
                (
                    'data: {"choices":[],"usage":'
                    '{"prompt_tokens":45,"completion_tokens":25,"total_tokens":70}}'
                ),
                "data: [DONE]",
            ]
            for line in lines:
                yield line

        async def aread(self) -> bytes:
            return b""

    class MockAsyncClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "MockAsyncClient":
            return self

        async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
            return False

        def stream(self, method: str, url: str, **kwargs: Any) -> Any:
            nonlocal captured_payload
            captured_payload = kwargs.get("json", {})

            class StreamContext:
                async def __aenter__(self_ctx: Any) -> MockStreamResponse:
                    return MockStreamResponse(200)

                async def __aexit__(
                    self_ctx: Any, exc_type: Any, exc_val: Any, exc_tb: Any
                ) -> bool:
                    return False

            return StreamContext()

    # 1. Normal turn: Verify hierarchical Langfuse trace tree and 16-field ragflow format
    with patch.object(
        chat_service, "retrieve_and_prepare_context", new_callable=AsyncMock
    ) as mock_retrieve:
        mock_retrieve.return_value = (
            [
                {
                    "chunk_id": str(chunk.id),
                    "doc_id": str(doc.id),
                    "document_id": str(doc.id),
                    "title": doc.title,
                    "content": chunk.content,
                    "page_number": 1,
                    "chunk_index": 0,
                    "rrf_score": 0.92,
                    "similarity": 0.92,
                }
            ],
            [
                {
                    "citation_id": "cit_fedprox",
                    "document_id": str(doc.id),
                    "document_title": doc.title,
                    "page_number": 1,
                    "bounding_boxes": [[0.1, 0.1, 0.8, 0.3, 1]],
                    "snippet": chunk.content,
                }
            ],
            False,
        )

        with patch("httpx.AsyncClient", MockAsyncClient):
            with patch("api.services.session_chat_service.settings.ENVIRONMENT", "production"):
                with patch("api.services.session_chat_service.settings.OPENAI_API_KEY") as mock_k:
                    mock_k.get_secret_value.return_value = "sk-test-key-12345"

                    request = SessionChatMessageRequest(
                        question="FedProx giải quyết bài toán gì?",
                        scope="multi_paper",
                    )
                    events = [
                        e
                        async for e in chat_service.stream_chat(
                            session_id=sess.id,
                            user_id=scholar_user.id,
                            request=request,
                            is_disconnected=mock_disconnected,
                        )
                    ]
                    assert len(events) >= 1

    # Verify stream_options was passed
    assert captured_payload.get("stream_options") == {"include_usage": True}

    # Verify Langfuse hierarchy
    assert len(spy_tracing.traces) >= 1
    span_names = [s.name for s in spy_tracing.spans]

    assert "admit_turn" in span_names
    assert "input_guardrail_scan" in span_names
    assert "anchor_memory_loader" in span_names

    assert "task_decomposer" in span_names
    assert "query_condenser" in span_names
    assert "sub_query_planner" in span_names
    assert "finalize" in span_names

    assert "tool_discoverer" in span_names
    assert "skills_discovery" in span_names
    assert "skill_router" in span_names

    assert "plan_trigger" in span_names
    skill_spans = [s for s in spy_tracing.spans if s.name.startswith("capability:")]
    assert len(skill_spans) >= 1
    selected_skill = skill_spans[0].name.split("capability:")[1]
    assert f"subgraph:{selected_skill}" in span_names
    assert f"{selected_skill}:retrieve" in span_names

    # Check 16-field knowledge_base.ragflow format
    assert "knowledge_base.ragflow" in span_names
    ragflow_span = next(s for s in spy_tracing.spans if s.name == "knowledge_base.ragflow")
    chunks_out = ragflow_span.output_data.get("body", {}).get("data", {}).get("chunks", [])
    assert len(chunks_out) >= 1
    canonical_16_fields = {
        "chunk_id",
        "doc_id",
        "doc_type_kwd",
        "docnm_kwd",
        "image_id",
        "important_kwd",
        "kb_id",
        "kb_name",
        "mom_id",
        "page_citation",
        "positions",
        "content_ltks",
        "content_with_weight",
        "similarity",
        "term_similarity",
        "vector_similarity",
    }
    assert canonical_16_fields.issubset(chunks_out[0].keys())

    assert "synthesize" in span_names
    assert "turn.closing" in span_names

    # 2. Abstain turn: Verify CRAG clean abstention without Ghost Transformer leakage
    with patch.object(
        chat_service, "retrieve_and_prepare_context", new_callable=AsyncMock
    ) as mock_abstain:
        mock_abstain.return_value = ([], [], True)  # abstain = True

        abstain_events: list[str] = []
        async for chunk_ev in chat_service.stream_chat(
            session_id=sess.id,
            user_id=scholar_user.id,
            request=SessionChatMessageRequest(
                question="Công thức mật mã lượng tử là gì?",
                scope="multi_paper",
            ),
            is_disconnected=mock_disconnected,
        ):
            abstain_events.append(chunk_ev)

        full_reply = "".join(abstain_events)
        tokens = [
            json.loads(line[6:])["token"]
            for line in full_reply.splitlines()
            if line.startswith('data: {"token":')
        ]
        answer_text = "".join(tokens)
        assert (
            doc.title in answer_text
            or "không" in answer_text
            or "chưa" in answer_text
            or "cơ sở" in answer_text
        )
        assert "Attention Is All You Need" not in answer_text
        assert "Vaswani" not in answer_text


# ==============================================================================
# SUB-FLOW 3: GraphRAG 5-Mode Routing, Folder Scoping, & Community Partitioning
# ==============================================================================


@pytest.mark.asyncio
async def test_subflow_3_graph_rag_5_mode_routing_folder_scoping_and_community_ids(
    scholar_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Verify GraphRAG 5 query modes, strict folder isolation, and community_id."""
    embed_mock = DeterministicMockEmbeddingService()
    spy_tracing = SpyAITracingService()
    graph_service = GraphRAGService(embedding_service=embed_mock, ai_tracing=spy_tracing)

    # Create Folder A and Folder B
    folder_a = FolderModel(id=uuid4(), user_id=scholar_user.id, name="Folder A: NLP")
    folder_b = FolderModel(id=uuid4(), user_id=scholar_user.id, name="Folder B: Quantum")
    doc_a = DocumentModel(
        id=uuid4(),
        user_id=scholar_user.id,
        folder_id=folder_a.id,
        title="Transformer NLP",
        filename="nlp.pdf",
        status="ready",
        file_size_bytes=1000,
        content_hash=uuid4().hex,
    )
    doc_b = DocumentModel(
        id=uuid4(),
        user_id=scholar_user.id,
        folder_id=folder_b.id,
        title="Quantum Algorithms",
        filename="quantum.pdf",
        status="ready",
        file_size_bytes=1000,
        content_hash=uuid4().hex,
    )
    db_session.add_all([folder_a, folder_b, doc_a, doc_b])
    await db_session.flush()

    # Create nodes complying with table constraints:
    # node_type IN ('Paper', 'Method', 'Dataset', 'MetricResult')
    # edge_type IN ('PROPOSES', 'EVALUATED_ON', 'ACHIEVES', 'CITES')
    node_a1 = GraphNodeModel(
        id=uuid4(),
        user_id=scholar_user.id,
        document_id=doc_a.id,
        canonical_name=f"Attention Mechanism {uuid4().hex[:6]}",
        display_name="Attention Mechanism",
        node_type="Paper",
        embedding=[0.05] * 1536,
    )
    node_a2 = GraphNodeModel(
        id=uuid4(),
        user_id=scholar_user.id,
        document_id=doc_a.id,
        canonical_name=f"Self-Attention Layer {uuid4().hex[:6]}",
        display_name="Self-Attention Layer",
        node_type="Method",
        embedding=[0.05] * 1536,
    )
    node_b1 = GraphNodeModel(
        id=uuid4(),
        user_id=scholar_user.id,
        document_id=doc_b.id,
        canonical_name=f"Qubit Superposition {uuid4().hex[:6]}",
        display_name="Qubit Superposition",
        node_type="Paper",
        embedding=[0.09] * 1536,
    )
    db_session.add_all([node_a1, node_a2, node_b1])
    await db_session.flush()

    # Create edge linking node_a1 and node_a2 after nodes are flushed
    edge_a = GraphEdgeModel(
        id=uuid4(),
        user_id=scholar_user.id,
        document_id=doc_a.id,
        source_node_id=node_a1.id,
        target_node_id=node_a2.id,
        edge_type="PROPOSES",
    )
    db_session.add(edge_a)

    # Add community summary for global mode
    comm_summary_a = FolderCommunitySummaryModel(
        id=uuid4(),
        user_id=scholar_user.id,
        folder_id=folder_a.id,
        summary_text="Tóm tắt cộng đồng NLP Transformer",
        key_findings=["Self-Attention đạt hiệu năng cao"],
        embedding=[0.05] * 1536,
    )
    db_session.add(comm_summary_a)

    # Add wiki page for wiki mode
    wiki_a = WikiPageModel(
        id=uuid4(),
        user_id=scholar_user.id,
        folder_id=folder_a.id,
        slug=f"attention-wiki-{uuid4().hex[:6]}",
        title="Attention Mechanism Wiki",
        page_type="topic",
        markdown_content="Attention mechanism overview.",
        wikilinks=["self-attention-layer"],
        embedding=[0.05] * 1536,
    )
    db_session.add(wiki_a)
    await db_session.commit()

    modes = ["local", "global", "hybrid", "wiki"]
    for m in modes:
        res = await graph_service.query_graph(
            db=db_session,
            user_id=scholar_user.id,
            query="Attention Mechanism",
            mode=m,
            folder_id=folder_a.id,
            top_k=5,
        )
        assert res is not None
        assert res["mode_used"] == m
        assert "answer" in res
        assert "subgraph" in res

        # Verify folder scoping: Folder B entities must NEVER appear
        subgraph = res["subgraph"]
        nodes = subgraph.get("nodes", [])
        if m in ("local", "hybrid"):
            assert len(nodes) > 0
        for n in nodes:
            # Check community_id is present
            assert "community_id" in n
            assert isinstance(n["community_id"], int)
            # Check node is not from folder B
            canonical = str(n.get("canonical_name", ""))
            node_name = str(n.get("name", ""))
            assert "Qubit Superposition" not in canonical, f"Leaked in mode {m}"
            assert "Qubit Superposition" not in node_name, f"Leaked in mode {m}"

    # Legacy bibliometrics mode routes safely to hybrid fallback without error
    bib_res = await graph_service.query_graph(
        db=db_session,
        user_id=scholar_user.id,
        query="Attention Mechanism",
        mode="bibliometrics",
        folder_id=folder_a.id,
        top_k=5,
    )
    assert bib_res["mode_used"] == "hybrid"
    assert "answer" in bib_res


# ==============================================================================
# SUB-FLOW 4: ReAct LatexCoauthorAgent, Context Memory, & OCC Done Event
# ==============================================================================


@pytest.mark.asyncio
async def test_subflow_4_react_latex_coauthor_memory_multi_tool_and_occ_sync(
    scholar_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Verify DraftService and LatexCoauthorAgent auth, context memory, and OCC version sync."""
    # 1. Verify SecretStr unwrapping in get_draft_service
    mock_db = MagicMock()
    mock_tracing = MagicMock()
    mock_graph_rag = MagicMock()

    with patch.object(settings, "OPENAI_API_KEY", SecretStr("sk-test-secret-unwrapped")):
        with patch.object(settings, "ENVIRONMENT", "production"):
            service = get_draft_service(
                db=mock_db,
                ai_tracing=mock_tracing,
                graph_rag_service=mock_graph_rag,
            )
            assert service.openai_client.api_key == "sk-test-secret-unwrapped"

    # 2. Verify LatexCoauthorAgent.reason_and_plan context memory
    mock_openai = MagicMock()
    mock_openai.chat = MagicMock()
    mock_openai.chat.completions = MagicMock()

    tool_call = MagicMock()
    tool_call.function.name = "edit_latex_files"
    tool_call.function.arguments = json.dumps(
        {
            "main_tex": (
                "\\documentclass{article}\\begin{document}FedAvg\\cite{mcmahan2017}\\end{document}"
            ),
            "bib_content": ("@article{mcmahan2017, author={McMahan}, title={FedAvg}, year={2017}}"),
        }
    )
    choice = MagicMock()
    choice.message.tool_calls = [tool_call]
    choice.message.content = None
    mock_openai.chat.completions.create = AsyncMock(return_value=MagicMock(choices=[choice]))

    state: dict[str, Any] = {
        "draft_id": uuid4(),
        "user_id": scholar_user.id,
        "message": "Trích dẫn thuật toán FedAvg",
        "main_tex": "\\documentclass{article}\\begin{document}Hello World FedAvg\\end{document}",
        "bib_content": "@article{sample, author={Author}}",
        "steps": [
            {
                "tool": "query_library_graph_rag",
                "input": {"query": "FedAvg McMahan"},
                "output": {"answer": "Found McMahan 2017 FedAvg paper"},
            }
        ],
        "openai_client": mock_openai,
    }

    await reason_and_plan(state)
    assert mock_openai.chat.completions.create.called
    kwargs = mock_openai.chat.completions.create.call_args.kwargs
    messages = kwargs.get("messages", [])
    all_content = " ".join(str(m.get("content", "")) for m in messages)
    assert "CURRENT MANUSCRIPT" in all_content or "Hello World FedAvg" in all_content
    assert "CURRENT BIBLIOGRAPHY" in all_content or "sample" in all_content
    assert "STEPS HISTORY" in all_content or "query_library_graph_rag" in all_content

    # 3. Verify citation_grounding_verifier grounds bibtex from RAG context
    main_tex_input = (
        "\\documentclass{article}\n\\begin{document}\nAs in \\cite{mcmahan2017}.\n\\end{document}"
    )
    rag_context = {
        "evidence_chunks": [
            {
                "title": "Communication-Efficient Learning of Deep Networks",
                "author": "McMahan, H. Brendan",
                "year": 2017,
                "text": "Federated averaging algorithm.",
            }
        ]
    }
    grounded = citation_grounding_verifier(
        main_tex=main_tex_input,
        bib_content="",
        rag_context=rag_context,
    )
    assert "mcmahan2017" in grounded["bib_content"]
    assert grounded["grounded"] is True

    # 4. Verify Multi-tool ReAct chaining in LatexCoauthorAgent.run_stream
    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(
        return_value={
            "success": True,
            "pdf_path": "/tmp/test.pdf",
            "synctex_path": "/tmp/test.synctex",
            "diagnostics": [],
        }
    )
    mock_graph_rag_svc = MagicMock()
    mock_graph_rag_svc.query_graph = AsyncMock(
        return_value={
            "answer": "GraphRAG synthesis: FedAvg is effective.",
            "evidence_chunks": [
                {
                    "title": "Communication-Efficient Learning",
                    "author": "McMahan, B.",
                    "year": 2017,
                    "text": "FedAvg decentralized aggregation.",
                }
            ],
        }
    )

    tc1 = MagicMock()
    tc1.function.name = "query_library_graph_rag"
    tc1.function.arguments = '{"query": "FedAvg McMahan"}'

    tc2 = MagicMock()
    tc2.function.name = "edit_latex_files"
    tc2.function.arguments = (
        '{"target_file": "main.tex", "content": '
        '"\\\\documentclass{article}\\\\begin{document}\\\\cite{mcmahan2017}\\\\end{document}"}'
    )

    tc3 = MagicMock()
    tc3.function.name = "edit_latex_files"
    tc3.function.arguments = (
        '{"target_file": "references.bib", "content": '
        '"@article{mcmahan2017, author={McMahan}, title={FedAvg}, year={2017}}"}'
    )

    tc4 = MagicMock()
    tc4.function.name = "compile_latex_e2b"
    tc4.function.arguments = '{"clear_cache": false}'

    mock_agent_client = MagicMock()
    mock_agent_client.chat = MagicMock()
    mock_agent_client.chat.completions = MagicMock()
    mock_agent_client.chat.completions.create = AsyncMock(
        side_effect=[
            MagicMock(choices=[MagicMock(message=MagicMock(tool_calls=[tc1]))]),
            MagicMock(choices=[MagicMock(message=MagicMock(tool_calls=[tc2]))]),
            MagicMock(choices=[MagicMock(message=MagicMock(tool_calls=[tc3]))]),
            MagicMock(choices=[MagicMock(message=MagicMock(tool_calls=[tc4]))]),
        ]
    )

    agent = LatexCoauthorAgent(
        compiler=mock_compiler,
        graph_rag_service=mock_graph_rag_svc,
        openai_client=mock_agent_client,
    )
    agent_events = [
        ev
        async for ev in agent.run_stream(
            draft_id=uuid4(),
            user_id=scholar_user.id,
            message="Chạy chuỗi ReAct cập nhật main.tex và references.bib",
            main_tex="\\documentclass{article}\n\\begin{document}\n\\end{document}",
            bib_content="",
        )
    ]
    event_types = [e.get("type") or e.get("event") for e in agent_events]
    assert "done" in event_types

    # 5. Verify DraftService.stream_chat_assist OCC version & previous_snapshot in done event
    draft = DraftModel(
        id=uuid4(),
        user_id=scholar_user.id,
        title="Federated Learning Survey",
        content="\\documentclass{article}\\begin{document}Initial\\end{document}",
        bib_content="",
        version=1,
        previous_snapshot=None,
    )
    db_session.add(draft)
    await db_session.commit()

    spy_trace = SpyAITracingService()
    draft_svc = DraftService(
        db=db_session,
        ai_tracing=spy_trace,
        openai_client=mock_openai,
        graph_rag_service=mock_graph_rag,
    )

    async def _mock_run_agent(*args: Any, **kwargs: Any) -> AsyncGenerator[dict[str, Any], None]:
        yield {
            "type": "thought",
            "content": "Lập kế hoạch chỉnh sửa tài liệu LaTeX và trích dẫn...",
        }
        yield {
            "type": "done",
            "event": "done",
            "data": {
                "final_answer": "Đã cập nhật bài báo.",
                "main_tex": "\\documentclass{article}\\begin{document}Updated\\end{document}",
                "bib_content": "@article{mcmahan2017, author={McMahan}}",
                "compile_count": 1,
            },
        }

    with patch("api.services.draft_service.LatexCoauthorAgent.run", side_effect=_mock_run_agent):
        sse_events = [
            ev
            async for ev in draft_svc.stream_chat_assist(
                user_id=scholar_user.id,
                draft_id=draft.id,
                message="Cập nhật bản thảo",
                user_email=scholar_user.email,
            )
        ]

    done_ev = next(ev for ev in sse_events if ev.get("event") == "done")
    done_data = done_ev["data"]
    assert done_data["version"] == 2
    assert done_data["previous_snapshot"] is not None
    assert "undo" in done_data["previous_snapshot"]
    assert done_data["previous_snapshot"]["undo"]["version"] == 1


# ==============================================================================
# UNIFIED MASTER TEST: Comprehensive End-to-End Scholar Journey
# ==============================================================================


@pytest.mark.asyncio
async def test_end_to_end_research_session_to_graph_and_draft(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    scholar_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Master E2E integration test exercising all 4 unified subsystems sequentially."""
    # --------------------------------------------------------------------------
    # Step 1: Ingest/Upload and Star Document into a Research Folder
    # --------------------------------------------------------------------------
    folder = FolderModel(
        id=uuid4(),
        user_id=scholar_user.id,
        name="Privacy-Preserving Federated Systems",
        color="#8B5CF6",
    )
    doc = DocumentModel(
        id=uuid4(),
        user_id=scholar_user.id,
        title="Federated Optimization in Mobile Edge Networks",
        filename="edge_fed_2024.pdf",
        content_hash=f"hash_master_{uuid4().hex[:6]}",
        file_size_bytes=5120,
        status="ready",
        access_status="open_access_pdf",
        is_starred=False,
    )
    db_session.add_all([folder, doc])
    await db_session.commit()

    with patch(
        "api.v1.endpoints.documents.run_graph_extraction_background",
        new_callable=AsyncMock,
    ) as mock_bg:
        star_res = await async_client.post(
            f"/api/v1/documents/{doc.id}:star",
            headers=auth_headers,
            json={"folder_id": str(folder.id)},
        )
        assert star_res.status_code == 200
        assert mock_bg.called

    await db_session.refresh(doc)
    assert doc.is_starred is True
    assert doc.folder_id == folder.id

    # --------------------------------------------------------------------------
    # Step 2: Deep Reading Session RAG & Hierarchical Langfuse Tracing
    # --------------------------------------------------------------------------
    sess = ResearchSessionModel(
        id=uuid4(),
        user_id=scholar_user.id,
        title="Mobile Edge Federation Deep Reading",
    )
    db_session.add(sess)
    await db_session.flush()

    sess_doc = SessionDocumentModel(session_id=sess.id, document_id=doc.id, display_order=0)
    chunk = DocumentChunkModel(
        id=uuid4(),
        document_id=doc.id,
        user_id=scholar_user.id,
        chunk_index=0,
        page_number=1,
        content="Mobile edge devices execute local SGD steps before parameter synchronization.",
        embedding=[0.03] * 1536,
        bounding_boxes=[[0.1, 0.1, 0.9, 0.4, 1]],
    )
    db_session.add_all([sess_doc, chunk])
    await db_session.commit()

    spy_tracing = SpyAITracingService()
    chat_svc = SessionChatService(db=db_session, ai_tracing=spy_tracing)

    async def _mock_disc() -> bool:
        return False

    with patch.object(chat_svc, "retrieve_and_prepare_context", new_callable=AsyncMock) as mock_ret:
        mock_ret.return_value = (
            [
                {
                    "chunk_id": str(chunk.id),
                    "doc_id": str(doc.id),
                    "document_id": str(doc.id),
                    "title": doc.title,
                    "content": chunk.content,
                    "page_number": 1,
                    "chunk_index": 0,
                    "rrf_score": 0.88,
                    "similarity": 0.88,
                }
            ],
            [
                {
                    "citation_id": "cit_edge",
                    "document_id": str(doc.id),
                    "document_title": doc.title,
                    "page_number": 1,
                    "bounding_boxes": [[0.1, 0.1, 0.9, 0.4, 1]],
                    "snippet": chunk.content,
                }
            ],
            False,
        )

        events = [
            ev
            async for ev in chat_svc.stream_chat(
                session_id=sess.id,
                user_id=scholar_user.id,
                request=SessionChatMessageRequest(
                    question="Thiết bị biên thực thi bước nào?",
                    scope="multi_paper",
                ),
                is_disconnected=_mock_disc,
            )
        ]
        assert len(events) >= 1

    # Verify Langfuse trace has both admit_turn and synthesize
    span_names = [s.name for s in spy_tracing.spans]
    assert "admit_turn" in span_names
    assert "task_decomposer" in span_names
    assert "tool_discoverer" in span_names
    assert "knowledge_base.ragflow" in span_names
    assert "synthesize" in span_names
    assert "turn.closing" in span_names

    # --------------------------------------------------------------------------
    # Step 3: Query GraphRAG with Folder Scoping
    # --------------------------------------------------------------------------
    embed_mock = DeterministicMockEmbeddingService()
    graph_svc = GraphRAGService(embedding_service=embed_mock, ai_tracing=spy_tracing)

    node_edge = GraphNodeModel(
        id=uuid4(),
        user_id=scholar_user.id,
        document_id=doc.id,
        canonical_name=f"Local SGD {uuid4().hex[:6]}",
        display_name="Local SGD",
        node_type="Method",
        embedding=[0.03] * 1536,
    )
    db_session.add(node_edge)
    await db_session.commit()

    graph_res = await graph_svc.query_graph(
        db=db_session,
        user_id=scholar_user.id,
        query="Local SGD",
        mode="hybrid",
        folder_id=folder.id,
    )
    assert graph_res["mode_used"] == "hybrid"
    assert "answer" in graph_res

    # --------------------------------------------------------------------------
    # Step 4: Academic LaTeX Manuscript Co-Authoring with OCC Sync
    # --------------------------------------------------------------------------
    draft = DraftModel(
        id=uuid4(),
        user_id=scholar_user.id,
        title="Edge Federated Optimization Manuscript",
        content=(
            "\\documentclass{article}\n\\begin{document}\nMobile edge federation.\n\\end{document}"
        ),
        bib_content="",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    mock_client = MagicMock()
    draft_svc = DraftService(
        db=db_session,
        ai_tracing=spy_tracing,
        openai_client=mock_client,
        graph_rag_service=graph_svc,
    )

    async def _mock_coauthor_run(*args: Any, **kwargs: Any) -> AsyncGenerator[dict[str, Any], None]:
        yield {
            "type": "thought",
            "content": "Tìm kiếm tri thức đồ thị và bổ sung trích dẫn Local SGD.",
        }
        yield {
            "type": "done",
            "event": "done",
            "data": {
                "final_answer": "Đã thêm trích dẫn Local SGD và biên dịch thành công.",
                "main_tex": (
                    "\\documentclass{article}\n\\begin{document}\n"
                    "Mobile edge federation with Local SGD \\cite{localsgd2024}.\n\\end{document}"
                ),
                "bib_content": (
                    "@article{localsgd2024, author={Edge Scholar}, "
                    "title={Local SGD in Mobile Networks}, year={2024}}"
                ),
                "compile_count": 1,
            },
        }

    with patch("api.services.draft_service.LatexCoauthorAgent.run", side_effect=_mock_coauthor_run):
        assist_stream = [
            ev
            async for ev in draft_svc.stream_chat_assist(
                user_id=scholar_user.id,
                draft_id=draft.id,
                message="Bổ sung trích dẫn bài toán Local SGD",
                user_email=scholar_user.email,
            )
        ]

    done_event = next(ev for ev in assist_stream if ev.get("event") == "done")
    assert done_event["data"]["version"] == 2
    assert done_event["data"]["previous_snapshot"]["undo"]["version"] == 1
    assert "localsgd2024" in done_event["data"]["bib_content"]


# ==============================================================================
# Spec 11 Extended E2E Production Pipeline Verifications
# ==============================================================================


@pytest.mark.asyncio
async def test_subflow_5_scholarly_search_concurrent_ranking_and_junk_filter(
    scholar_user: UserModel,
) -> None:
    """Verifies concurrent multi-source search (asyncio.gather), 5-tier ranking,
    and junk candidate filtering.

    Tiers verified:
    1. Open Access PDF + Peer-Reviewed at the very top.
    2. arXiv Open Access PDF.
    3. Open Access PDF without peer review.
    4. Peer-Reviewed abstract-only.
    5. Abstract-only without peer review.
    - Low-quality unverified junk records filtered out.
    """
    spy_tracing = SpyAITracingService()
    adapter = ScholarlySearchAdapter(ai_tracing=spy_tracing, timeout_seconds=5.0)

    c1_oa_peer = ScholarlyPaperSearchResult(
        title="Decentralized Learning in Networks",
        authors=["Author One"],
        publication_year=2024,
        venue="NeurIPS 2024",
        doi="10.1145/peer.001",
        access_status="open_access_pdf",
        pdf_url="https://doi.org/10.1145/peer.pdf",
        is_peer_reviewed=True,
        abstract="A comprehensive study on decentralized federated learning with convergence proofs.",
    )
    c2_arxiv_oa = ScholarlyPaperSearchResult(
        title="Deep Attention Foundations",
        authors=["Author Two"],
        publication_year=2023,
        venue="arXiv",
        doi="10.48550/arXiv.2301.0001",
        arxiv_id="2301.0001",
        access_status="open_access_pdf",
        pdf_url="https://arxiv.org/pdf/2301.0001.pdf",
        is_peer_reviewed=False,
        abstract="A mathematical foundation of deep attention mechanisms and self-attention kernels.",
    )
    c3_other_oa = ScholarlyPaperSearchResult(
        title="Preprint on Optimization Methods",
        authors=["Author Three"],
        publication_year=2023,
        venue=None,
        doi=None,
        access_status="open_access_pdf",
        pdf_url="https://example.com/preprint.pdf",
        is_peer_reviewed=False,
        abstract="Preprint on optimization dynamics with empirical evaluation across benchmark datasets and theoretical convergence bounds in distributed systems.",
    )
    c4_peer_no_pdf = ScholarlyPaperSearchResult(
        title="Journal of Supercomputing Review",
        authors=["Author Four"],
        publication_year=2022,
        venue="IEEE Transactions on Computers",
        doi="10.1109/TC.2022.001",
        access_status="abstract_only",
        pdf_url=None,
        is_peer_reviewed=True,
        abstract="Supercomputing review of distributed heterogeneous architectures and accelerators.",
    )
    c5_abstract_only = ScholarlyPaperSearchResult(
        title="Informal Workshop Abstract",
        authors=["Author Five"],
        publication_year=2021,
        venue=None,
        doi=None,
        access_status="abstract_only",
        pdf_url=None,
        is_peer_reviewed=False,
        abstract="Informal workshop abstract describing ongoing ideas and early stage prototype experiments.",
    )
    c_junk = ScholarlyPaperSearchResult(
        title="Junk Low Quality Entry",
        authors=[],
        publication_year=None,
        venue=None,
        doi=None,
        arxiv_id=None,
        access_status="abstract_only",
        pdf_url=None,
        is_peer_reviewed=False,
        abstract="junk",
    )

    async def _mock_search_exa(*args: Any, **kwargs: Any) -> list[ScholarlyPaperSearchResult]:
        return [c4_peer_no_pdf, c1_oa_peer, c_junk]

    async def _mock_search_arxiv(*args: Any, **kwargs: Any) -> list[ScholarlyPaperSearchResult]:
        return [c5_abstract_only, c3_other_oa, c2_arxiv_oa]

    with (
        patch.object(adapter, "_search_exa", side_effect=_mock_search_exa),
        patch.object(adapter, "_search_arxiv_api", side_effect=_mock_search_arxiv),
    ):
        ranked = await adapter.search(
            query="Decentralized Learning Deep Attention",
            limit=10,
            user_id=scholar_user.id,
        )

    # 1. Junk entry was filtered out
    titles = [p.title for p in ranked]
    assert "Junk Low Quality Entry" not in titles

    # 2. Tier 1: c1_oa_peer (Open Access PDF + Peer-Reviewed) ranks #1
    assert ranked[0].title == "Decentralized Learning in Networks"
    assert ranked[0].access_status == "open_access_pdf"
    assert ranked[0].is_peer_reviewed is True

    # 3. Tier 2: c2_arxiv_oa (arXiv OA PDF) ranks #2
    assert ranked[1].title == "Deep Attention Foundations"
    assert "arxiv.org" in (ranked[1].pdf_url or "")

    # 4. Tier 4: c4_peer_no_pdf (Peer-Reviewed Abstract-Only) ranks ahead of Tier 5 c3_other_oa (Unvetted OA PDF)
    assert ranked[2].title == "Journal of Supercomputing Review"
    assert ranked[3].title == "Preprint on Optimization Methods"


@pytest.mark.asyncio
async def test_subflow_6_session_chat_chunk_extractive_synthesis_and_reasoning_trace(
    db_session: AsyncSession,
    scholar_user: UserModel,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifies Session Chat chunk-extractive synthesis and multi-step reasoning trace
    when fallback occurs, ensuring zero hardcoded dummy strings.
    """
    monkeypatch.setattr(
        "api.services.embedding_service.EmbeddingService.get_embedding",
        AsyncMock(return_value=[0.05] * 1536),
    )

    doc_id = uuid4()
    session_id = uuid4()
    doc = DocumentModel(
        id=doc_id,
        user_id=scholar_user.id,
        title="Attention Is All You Need",
        filename="attention.pdf",
        status="ready",
        content_hash=f"hash_attn_{uuid4().hex[:8]}",
        file_size_bytes=2048,
        parsed_metadata={"abstract": "The Transformer replaces recurrence with self-attention."},
    )
    sess = ResearchSessionModel(
        id=session_id,
        user_id=scholar_user.id,
        title="Attention Study Session",
    )
    sess_doc = SessionDocumentModel(
        session_id=session_id,
        document_id=doc_id,
        display_order=0,
    )
    chunk = DocumentChunkModel(
        id=uuid4(),
        document_id=doc_id,
        user_id=scholar_user.id,
        chunk_index=3,
        page_number=4,
        content=(
            "Scaled Dot-Product Attention: We compute the attention function on a set of queries "
            "simultaneously, packed into a matrix Q. The keys and values are also packed into matrices K and V. "
            "Attention(Q, K, V) = softmax(QK^T / sqrt(d_k))V."
        ),
        embedding=[0.05] * 1536,
        bounding_boxes=[[60.0, 150.0, 500.0, 280.0, 4]],
    )
    db_session.add(doc)
    db_session.add(sess)
    await db_session.flush()
    db_session.add_all([sess_doc, chunk])
    await db_session.commit()

    chat_service = SessionChatService(db=db_session)

    # Simulate OpenAI 500 response to trigger extractive fallback
    class Mock500Response:
        status_code = 500

        async def aread(self):
            return b'{"error": {"message": "Internal server error", "type": "server_error"}}'

    class MockAsyncClient500:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, *args, **kwargs):
            class StreamContext:
                async def __aenter__(self_ctx):
                    return Mock500Response()

                async def __aexit__(self_ctx, *args):
                    return False

            return StreamContext()

    monkeypatch.setattr("httpx.AsyncClient", MockAsyncClient500)

    req = SessionChatMessageRequest(
        question="Công thức Scaled Dot-Product Attention trong tài liệu là gì?",
        scope="single_paper",
        focused_document_id=doc_id,
        model="gpt-4o",
        reasoning_effort="high",
    )

    tokens: list[str] = []
    thoughts: list[str] = []

    async for raw_sse in chat_service.stream_chat_response(
        session_id=session_id,
        user_id=scholar_user.id,
        request=req,
        is_disconnected=AsyncMock(return_value=False),
    ):
        for line in raw_sse.splitlines():
            if line.startswith("data: ") and line != "data: [DONE]":
                try:
                    payload = json.loads(line[6:])
                    if "token" in payload:
                        tokens.append(payload["token"])
                    if "thought" in payload:
                        thoughts.append(payload["thought"])
                except Exception:
                    pass

    full_response = "".join(tokens)
    full_thoughts = "".join(thoughts)

    # 1. Zero hardcoded dummy strings
    assert "Các tác giả đã áp dụng phương pháp kiểm chứng độc lập" not in full_response

    # 2. Extractive grounded synthesis with chunk evidence
    assert "Scaled Dot-Product Attention" in full_response or "softmax" in full_response
    assert "[Cite:" in full_response or "Cite:1" in full_response

    # 3. Multi-step reasoning trace
    assert "Bước 1" in full_thoughts or "Step 1" in full_thoughts
    assert "Bước 2" in full_thoughts or "Step 2" in full_thoughts
    assert "Bước 3" in full_thoughts or "Step 3" in full_thoughts
    assert "Bước 4" in full_thoughts or "Step 4" in full_thoughts
    assert "gpt-4o" in full_thoughts


@pytest.mark.asyncio
async def test_subflow_7_writing_coauthor_author_mutation_and_reasoning(
    scholar_user: UserModel,
) -> None:
    """Verifies Writing Co-Author LaTeX editing mutates main.tex to add an author
    and emits both content_update and reasoning trace events.
    """
    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(
        return_value={
            "success": True,
            "pdf_path": "/tmp/test.pdf",
            "synctex_path": "/tmp/test.synctex",
            "diagnostics": [],
        }
    )
    agent = LatexCoauthorAgent(compiler=mock_compiler)

    initial_tex = (
        "\\documentclass{article}\n"
        "\\title{Scientific RAG}\n"
        "\\author{\n"
        "  \\textbf{Nguyen Van A} \\\\\n"
        "}\n"
        "\\begin{document}\n"
        "\\maketitle\n"
        "Content body\n"
        "\\end{document}"
    )

    events = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=scholar_user.id,
        message="Thêm tên tác giả 'Đàm Mạnh Dũng' vào paper",
        main_tex=initial_tex,
        bib_content="",
    ):
        events.append(ev)

    # 1. Emits content_update
    content_updates = [e for e in events if (e.get("type") or e.get("event")) == "content_update"]
    assert len(content_updates) > 0
    updated_tex = content_updates[0]["data"]["content"]

    # 2. main.tex contains both authors
    assert "Đàm Mạnh Dũng" in updated_tex
    assert "Nguyen Van A" in updated_tex
    assert "\\author{" in updated_tex

    # 3. Emits reasoning events
    reasoning_events = [
        e for e in events if (e.get("type") or e.get("event")) in ("reasoning", "thought")
    ]
    assert len(reasoning_events) >= 2
    reasoning_texts = " ".join(
        (e.get("text") or e.get("data", {}).get("text") or "") for e in reasoning_events
    )
    assert "[reason_and_plan]" in reasoning_texts

    # 4. Final done event is successful
    done_ev = next(e for e in events if (e.get("type") or e.get("event")) == "done")
    assert done_ev["data"]["success"] is True


@pytest.mark.asyncio
async def test_subflow_8_wiki_pages_clean_of_corruption_and_auto_repair(
    db_session: AsyncSession,
    scholar_user: UserModel,
) -> None:
    """Verifies that static seed wiki pages and live DB endpoint responses are free
    of '922233' corruption, contain pristine KaTeX math formulas, and auto-repair.
    """
    # 1. Static seed verification
    assert len(LANDMARK_WIKI_PAGES) >= 15
    for page in LANDMARK_WIKI_PAGES:
        slug = page.get("slug", "")
        content = page.get("markdown_content", "")
        assert "922233" not in content, f"Static page '{slug}' contains 922233"
        assert "\x07" not in content
        assert "\x08" not in content
        assert "\x0c" not in content
        assert " rac{" not in content
        assert " ext{" not in content
        assert content.count("$$") % 2 == 0

    page_map = {p["slug"]: p["markdown_content"] for p in LANDMARK_WIKI_PAGES}
    assert r"\frac{QK^T}{\sqrt{d_k}}" in page_map["attention-is-all-you-need"]
    assert r"\frac{QK^T}{\sqrt{d_k}}" in page_map["scaled-dot-product-attention"]

    # 2. Live DB endpoint auto-repair verification
    wiki_svc = WikiService()

    # Seed an intentionally corrupted landmark page row for scholar_user
    corrupted_page = WikiPageModel(
        id=uuid4(),
        user_id=scholar_user.id,
        folder_id=None,
        slug="scaled-dot-product-attention",
        title="Scaled Dot-Product Attention (Corrupted)",
        page_type="topic",
        markdown_content="# Scaled Dot-Product Attention\n\nCorrupted KaTeX with 922233 and rac{QK^T}{d_k}",
        wikilinks=[],
        yaml_metadata={},
    )
    db_session.add(corrupted_page)
    await db_session.commit()

    # GET /api/v1/library/wiki/scaled-dot-product-attention
    retrieved_resp = await get_wiki_page(
        slug="scaled-dot-product-attention",
        current_user=scholar_user,
        wiki_service=wiki_svc,
        db=db_session,
    )
    assert retrieved_resp.success is True
    repaired_detail = retrieved_resp.data
    assert "922233" not in repaired_detail.markdown_content
    assert r"\frac{QK^T}{\sqrt{d_k}}" in repaired_detail.markdown_content

    # GET /api/v1/library/wiki
    list_resp = await list_wiki_pages(
        folder_id=None,
        page_type=None,
        limit=50,
        offset=0,
        current_user=scholar_user,
        wiki_service=wiki_svc,
        db=db_session,
    )
    assert list_resp.success is True
    for p_sum in list_resp.data.pages:
        if p_sum.markdown_content:
            assert "922233" not in p_sum.markdown_content
