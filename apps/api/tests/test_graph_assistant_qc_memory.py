"""TDD tests for `/graph` (library.py + GraphAgent + GraphRAGService) 5-Stage QC Traces, Dual Memory & 100-Paper Retrieval."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import httpx
import openai
import pytest
import pytest_asyncio
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.graph import GraphEdgeModel, GraphNodeModel
from api.db.models.graph_message import GraphMessageModel
from api.db.models.session import ResearchSessionModel
from api.db.models.user import UserModel
from api.services.ai_tracing_service import (
    QC_STAGE_1_LOAD_MEMORY,
    QC_STAGE_2_NORMALIZE_QUESTION,
    QC_STAGE_3_RETRIEVE_EVIDENCE,
    QC_STAGE_4_GENERATE_ANSWER,
    QC_STAGE_5_VERIFY_AND_SAVE,
    AITracingService,
)
from api.services.auth_service import AuthService
from api.services.graph_rag_service import GraphRAGService
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


class _FakeOtelSpan:
    def __init__(self) -> None:
        self.attributes: dict[str, object] = {}

    def is_recording(self) -> bool:
        return True

    def set_attribute(self, key: str, value: object) -> None:
        self.attributes[key] = value


class _FakeRawSpan:
    def __init__(self, trace_id: str = "trace-graph-qc-001") -> None:
        self.trace_id = trace_id
        self._otel_span = _FakeOtelSpan()
        self.updates: list[dict[str, object]] = []
        self.scores: list[dict[str, object]] = []

    def update(self, **kwargs: object) -> None:
        self.updates.append(kwargs)

    def score(self, **kwargs: object) -> None:
        self.scores.append(kwargs)

    def score_trace(self, **kwargs: object) -> None:
        self.scores.append(kwargs)


class _FakeContextManager:
    def __init__(self, raw_span: _FakeRawSpan) -> None:
        self._raw_span = raw_span

    def __enter__(self) -> _FakeRawSpan:
        return self._raw_span

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> bool:
        return False


class _FakeLangfuseClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.spans: list[_FakeRawSpan] = []

    def start_as_current_observation(self, **kwargs: object) -> _FakeContextManager:
        self.calls.append(kwargs)
        span = _FakeRawSpan(trace_id="trace-graph-qc-001")
        self.spans.append(span)
        return _FakeContextManager(span)

    def get_current_trace_id(self) -> str:
        return "trace-graph-qc-001"


def _parse_sse(raw: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in raw.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        ev_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        if data_lines:
            events.append((ev_name, json.loads("\n".join(data_lines))))
    return events


def _unit_vec(dim: int, idx: int, scale: float = 1.0) -> list[float]:
    v = [0.0] * dim
    v[idx] = scale
    return v


class _DeterministicEmbedder:
    def __init__(self, mapping: dict[str, list[float]]) -> None:
        self.mapping = mapping
        self.dim = 1536

    async def get_embedding(self, text: str) -> list[float]:
        low = (text or "").lower()
        for k, vec in self.mapping.items():
            if k.lower() in low:
                return vec
        return _unit_vec(self.dim, 999)


@pytest_asyncio.fixture
async def graph_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    token = auth_headers["Authorization"].split(" ")[1]
    uid = UUID(AuthService.decode_token(token)["sub"])
    user = await db_session.get(UserModel, uid)
    assert user is not None
    return user


@pytest.mark.asyncio
async def test_graph_assistant_emits_5_stage_qc_trace_and_injects_dual_memory_turn_7(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    graph_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Verify graph.assistant.turn emits Steps 1-5, zero admit_turn/gpt-4o, and injects Dual Memory on Turn 7."""
    folder = FolderModel(id=uuid4(), user_id=graph_user.id, name="LLM Serving")
    doc = DocumentModel(
        id=uuid4(),
        user_id=graph_user.id,
        folder_id=folder.id,
        title="PagedAttention: Efficient Memory Management for LLM Serving",
        filename="pagedattention.pdf",
        status="ready",
        content_hash=f"hash_{uuid4().hex[:10]}",
        file_size_bytes=2048,
        is_persistent=True,
    )
    db_session.add_all([folder, doc])
    await db_session.flush()

    node_paper = GraphNodeModel(
        id=uuid4(),
        user_id=graph_user.id,
        document_id=doc.id,
        node_type="Paper",
        canonical_name="pagedattention",
        display_name="PagedAttention",
        metadata_json={"year": 2023, "document_id": str(doc.id)},
    )
    chunk = DocumentChunkModel(
        id=uuid4(),
        user_id=graph_user.id,
        document_id=doc.id,
        chunk_index=0,
        page_number=2,
        content="PagedAttention reduces KV-cache memory waste to under 4% via virtual memory paging.",
        bounding_boxes=[[10.0, 20.0, 200.0, 40.0]],
        token_count=16,
    )
    thread = ResearchSessionModel(
        id=uuid4(),
        user_id=graph_user.id,
        workspace_type="graph",
        folder_id=folder.id,
        title="Graph QC Thread",
    )
    db_session.add_all([node_paper, chunk, thread])
    await db_session.flush()

    edge = GraphEdgeModel(
        id=uuid4(),
        user_id=graph_user.id,
        document_id=doc.id,
        source_node_id=node_paper.id,
        target_node_id=node_paper.id,
        edge_type="CITES",
        evidence_chunk_id=chunk.id,
        page_number=2,
    )
    db_session.add(edge)

    base_ts = datetime.now(UTC) - timedelta(minutes=30)
    prior_pairs = [
        (
            r"Dùng ngân sách GPU FP16 24GB, trả lời bằng tiếng Việt và giữ ký hiệu \mathbf{Q}, \mathbf{K}, \mathbf{V}.",
            r"Đã ghi nhận FP16 24GB, tiếng Việt và ký hiệu \mathbf{Q}, \mathbf{K}, \mathbf{V}.",
        ),
        ("Explain KV-cache waste.", "Contiguous allocation wastes over 60% of KV-cache memory."),
        ("What does PagedAttention do?", "It partitions KV cache into non-contiguous blocks."),
        (
            "What throughput gain is reported?",
            "Up to 2-4x higher throughput than FasterTransformer.",
        ),
        (
            "Đổi ngân sách GPU từ FP16 24GB sang INT8 16GB, giữ nguyên ký hiệu Turn 1.",
            "Đã cập nhật sang INT8 16GB và giữ nguyên ký hiệu.",
        ),
        ("Which system implements PagedAttention?", "vLLM implements PagedAttention."),
    ]
    for idx, (q, a) in enumerate(prior_pairs):
        u_ts = base_ts + timedelta(minutes=idx * 2)
        a_ts = u_ts + timedelta(seconds=5)
        db_session.add(
            GraphMessageModel(
                id=uuid4(),
                user_id=graph_user.id,
                thread_id=thread.id,
                folder_id=folder.id,
                role="user",
                content=q,
                created_at=u_ts,
            )
        )
        db_session.add(
            GraphMessageModel(
                id=uuid4(),
                user_id=graph_user.id,
                thread_id=thread.id,
                folder_id=folder.id,
                role="assistant",
                content=a,
                created_at=a_ts,
            )
        )
    await db_session.commit()

    captured_calls: list[dict[str, Any]] = []

    async def _step1_stream() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_item.added",
            output_index=0,
            item={
                "id": "fc_1",
                "type": "function_call",
                "call_id": "call_graph_1",
                "name": "search_knowledge_graph",
                "arguments": '{"query": "PagedAttention", "mode": "hybrid"}',
            },
        )
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=0,
            item={
                "id": "fc_1",
                "type": "function_call",
                "call_id": "call_graph_1",
                "name": "search_knowledge_graph",
                "arguments": '{"query": "PagedAttention", "mode": "hybrid"}',
            },
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_1",
                usage=SimpleNamespace(input_tokens=200, output_tokens=25, total_tokens=225),
            ),
        )

    async def _step2_stream() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.reasoning_summary_text.delta",
            delta="Reviewing memory digest and graph hits.",
        )
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="Với ngân sách INT8 16GB, PagedAttention giảm lãng phí KV-cache xuống dưới 4%.",
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_2",
                usage=SimpleNamespace(input_tokens=310, output_tokens=40, total_tokens=350),
            ),
        )

    stream_iter_idx = 0

    async def _responses_create(**kwargs: Any) -> Any:
        nonlocal stream_iter_idx
        captured_calls.append(kwargs)
        if kwargs.get("stream"):
            stream_iter_idx += 1
            return _step1_stream() if stream_iter_idx == 1 else _step2_stream()
        # Compaction call in Stage 5
        return SimpleNamespace(
            output_text=(
                "[User Constraints & Preferences]\n"
                "- Hardware/GPU: INT8 16GB\n"
                "- Language: tiếng Việt\n"
                r"- Notation: \mathbf{Q}, \mathbf{K}, \mathbf{V}"
                "\n\n"
                "[Established Findings & Numbers]\n"
                "- PagedAttention reduces KV-cache waste under 4%.\n\n"
                "[Target Scope]\n"
                "- PagedAttention\n\n"
                "[Open Thread Direction]\n"
                "- Summarize serving optimization under INT8 16GB."
            ),
            usage=SimpleNamespace(input_tokens=180, output_tokens=50, total_tokens=230),
        )

    fake_client = SimpleNamespace(
        responses=SimpleNamespace(create=AsyncMock(side_effect=_responses_create))
    )
    fake_langfuse = _FakeLangfuseClient()
    tracer = AITracingService(enabled=False, content_mode="full")
    tracer.client = fake_langfuse

    from api.deps import get_ai_tracing_service as dep_tracing
    from api.deps import get_graph_rag_service as dep_rag
    from api.main import app

    rag_svc = GraphRAGService(embedding_service=None, openai_client=fake_client, ai_tracing=tracer)
    app.dependency_overrides[dep_tracing] = lambda: tracer
    app.dependency_overrides[dep_rag] = lambda: rag_svc

    try:
        with (
            patch(
                "api.adapters.mock_llm.resolve_openai_key_for_user",
                AsyncMock(return_value="sk-test-graph-qc-key-123456"),
            ),
            patch(
                "api.services.openai_client_factory.create_async_openai_client",
                return_value=fake_client,
            ),
        ):
            async with async_client.stream(
                "POST",
                "/api/v1/library/graph/chat:stream",
                headers=auth_headers,
                json={
                    "message": "Tổng hợp PagedAttention với ngân sách GPU hiện tại.",
                    "thread_id": str(thread.id),
                    "folder_id": str(folder.id),
                },
            ) as resp:
                assert resp.status_code == 200
                raw_text = await resp.aread()
                events = _parse_sse(raw_text.decode("utf-8"))
    finally:
        app.dependency_overrides.pop(dep_tracing, None)
        app.dependency_overrides.pop(dep_rag, None)

    assert any(n == "done" for n, _ in events)
    assert not any(n == "error" for n, _ in events)

    # Verify default model resolved to gpt-6-luna (never gpt-4o)
    stream_calls = [c for c in captured_calls if c.get("stream") is True]
    assert stream_calls[0]["model"] == "gpt-6-luna"
    first_input_text = "\n".join(
        m.get("content")
        if isinstance(m.get("content"), str)
        else json.dumps(m.get("content"), ensure_ascii=False)
        for m in stream_calls[0]["input"]
    )
    assert "Long-Term" in first_input_text
    assert r"\mathbf{Q}, \mathbf{K}, \mathbf{V}" in first_input_text
    assert "INT8 16GB" in first_input_text

    # Verify unified root trace + Steps 1-5 + zero admit_turn / gpt-4o
    from langfuse import LangfuseOtelSpanAttributes as A

    obs_names = [c["name"] for c in fake_langfuse.calls]
    assert obs_names[0] == "graph.assistant.turn"
    assert "admit_turn" not in obs_names
    root_otel = fake_langfuse.spans[0]._otel_span.attributes
    assert root_otel[A.AS_ROOT] is True
    assert root_otel[A.TRACE_NAME] == "graph.assistant.turn"
    assert root_otel[A.TRACE_SESSION_ID] == str(thread.id)

    for stage_name in (
        QC_STAGE_1_LOAD_MEMORY,
        QC_STAGE_2_NORMALIZE_QUESTION,
        QC_STAGE_3_RETRIEVE_EVIDENCE,
        QC_STAGE_4_GENERATE_ANSWER,
        QC_STAGE_5_VERIFY_AND_SAVE,
    ):
        assert stage_name in obs_names, f"Missing QC stage in /graph trace: {stage_name}"

    stage3_call = next(c for c in fake_langfuse.calls if c["name"] == QC_STAGE_3_RETRIEVE_EVIDENCE)
    assert stage3_call["as_type"] == "retriever"
    assert any(c["name"] == "tool.search_knowledge_graph" for c in fake_langfuse.calls)

    root_final_update = fake_langfuse.spans[0].updates[-1]
    assert root_final_update["metadata"]["qc_verdict"] == "PASS"
    root_scores = {s["name"]: s["value"] for s in fake_langfuse.spans[0].scores}
    assert root_scores["qc_passed"] == 1.0

    # Verify long-term memory digest persisted on research_sessions
    thread_id = thread.id
    db_session.expire_all()
    refreshed_thread = await db_session.get(ResearchSessionModel, thread_id)
    assert refreshed_thread is not None
    assert refreshed_thread.memory_summary
    assert refreshed_thread.memory_summary_turn_count >= 1


@pytest.mark.asyncio
async def test_graph_assistant_flags_folder_isolation_leak_and_401_auth_error(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    graph_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Verify Step 5 catches out-of-scope folder document leaks as FOLDER_ISOLATION_LEAK and classifies 401."""
    folder_a = FolderModel(id=uuid4(), user_id=graph_user.id, name="Folder A")
    folder_b = FolderModel(id=uuid4(), user_id=graph_user.id, name="Folder B")
    doc_b = DocumentModel(
        id=uuid4(),
        user_id=graph_user.id,
        folder_id=folder_b.id,
        title="Secret Folder B Paper",
        filename="secret_b.pdf",
        status="ready",
        content_hash=f"hash_b_{uuid4().hex[:8]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    db_session.add_all([folder_a, folder_b, doc_b])
    await db_session.commit()

    # 1. Simulate a tool returning an out-of-scope document_id from Folder B when scoped to Folder A
    async def _leaking_agent_stream(*args: Any, **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        yield {
            "event": "observation",
            "data": {
                "name": "search_knowledge_graph",
                "result": {
                    "status": "success",
                    "nodes": [
                        {
                            "id": str(uuid4()),
                            "document_id": str(doc_b.id),
                            "type": "Paper",
                            "name": "Secret Folder B Paper",
                        }
                    ],
                    "edges": [],
                    "evidence_chunks": [],
                },
            },
        }
        yield {"event": "delta", "data": {"content": "Found Secret Folder B Paper."}}
        yield {
            "event": "done",
            "data": {"answer": "Found Secret Folder B Paper.", "status": "completed"},
        }

    fake_lf_leak = _FakeLangfuseClient()
    tracer_leak = AITracingService(enabled=False, content_mode="full")
    tracer_leak.client = fake_lf_leak

    from api.deps import get_ai_tracing_service as dep_tracing
    from api.main import app

    app.dependency_overrides[dep_tracing] = lambda: tracer_leak
    try:
        with patch(
            "api.agents.graph_agent.GraphAgent.stream_chat", side_effect=_leaking_agent_stream
        ):
            async with async_client.stream(
                "POST",
                "/api/v1/library/graph/chat:stream",
                headers=auth_headers,
                json={"message": "Search papers in Folder A", "folder_id": str(folder_a.id)},
            ) as resp:
                assert resp.status_code == 200
                await resp.aread()
    finally:
        app.dependency_overrides.pop(dep_tracing, None)

    leak_root_meta = fake_lf_leak.spans[0].updates[-1]["metadata"]
    assert leak_root_meta["qc_verdict"] == "FAIL"
    assert leak_root_meta["qc_error_category"] == "FOLDER_ISOLATION_LEAK"
    assert leak_root_meta["qc_failed_stage"] == QC_STAGE_5_VERIFY_AND_SAVE

    # 2. Simulate 401 AuthenticationError during GraphAgent stream -> AUTH_API_KEY_INVALID_OR_EXPIRED
    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    resp_401 = httpx.Response(status_code=401, request=req)
    auth_exc = openai.AuthenticationError(
        "Incorrect API key: sk-proj-graph-secret-1234567890abcdef",
        response=resp_401,
        body={"error": {"code": "invalid_api_key"}},
    )

    async def _failing_agent_stream(*args: Any, **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        raise auth_exc
        yield {}  # pragma: no cover

    fake_lf_auth = _FakeLangfuseClient()
    tracer_auth = AITracingService(enabled=False, content_mode="redacted")
    tracer_auth.client = fake_lf_auth
    app.dependency_overrides[dep_tracing] = lambda: tracer_auth
    try:
        with patch(
            "api.agents.graph_agent.GraphAgent.stream_chat", side_effect=_failing_agent_stream
        ):
            async with async_client.stream(
                "POST",
                "/api/v1/library/graph/chat:stream",
                headers=auth_headers,
                json={"message": "Trigger 401 error", "folder_id": str(folder_a.id)},
            ) as resp:
                assert resp.status_code == 200
                body = (await resp.aread()).decode("utf-8")
                assert "event: error" in body
    finally:
        app.dependency_overrides.pop(dep_tracing, None)

    auth_root_update = fake_lf_auth.spans[0].updates[-1]
    assert auth_root_update["metadata"]["qc_verdict"] == "FAIL"
    assert auth_root_update["metadata"]["qc_error_category"] == "AUTH_API_KEY_INVALID_OR_EXPIRED"
    assert auth_root_update["metadata"]["qc_failed_stage"] == QC_STAGE_4_GENERATE_ANSWER
    assert "sk-proj-graph-secret-1234567890abcdef" not in json.dumps(auth_root_update)


@pytest.mark.asyncio
async def test_graph_rag_100_paper_needle_and_cross_vocab_alias_retrieval(
    db_session: AsyncSession,
    graph_user: UserModel,
) -> None:
    """Verify fused 2-step CTE surfaces needle paper #87 despite 5 dominant hubs & resolves cross-vocabulary aliases."""
    folder = FolderModel(id=uuid4(), user_id=graph_user.id, name="100-Paper Benchmark")
    db_session.add(folder)
    await db_session.flush()

    v_hub = _unit_vec(1536, 1)
    v_needle_chunk = _unit_vec(1536, 2)
    v_other = _unit_vec(1536, 3)

    # Seed 5 hub papers (each with 4 nodes sharing v_hub) + 94 distractors + Paper #87 (needle) + Paper #88 (alias)
    needle_doc_id = uuid4()
    alias_doc_id = uuid4()

    docs: list[DocumentModel] = []
    nodes: list[GraphNodeModel] = []
    chunks: list[DocumentChunkModel] = []

    for i in range(100):
        if i == 86:
            doc = DocumentModel(
                id=needle_doc_id,
                user_id=graph_user.id,
                folder_id=folder.id,
                title="Sparse Routing in Heterogeneous Clusters",
                filename=f"paper_{i:03d}.pdf",
                status="ready",
                content_hash=f"hash_p_{i}_{uuid4().hex[:6]}",
                file_size_bytes=1024,
                is_persistent=True,
            )
            docs.append(doc)
            nodes.append(
                GraphNodeModel(
                    id=uuid4(),
                    user_id=graph_user.id,
                    document_id=doc.id,
                    node_type="Paper",
                    canonical_name=f"paper_{i}_sparse_routing",
                    display_name="Sparse Routing in Heterogeneous Clusters",
                    embedding=v_other,  # Paper node embedding does NOT match v_hub!
                )
            )
            chunks.append(
                DocumentChunkModel(
                    id=uuid4(),
                    user_id=graph_user.id,
                    document_id=doc.id,
                    chunk_index=0,
                    page_number=7,
                    content="On benchmark Z, NeedleMetric-X97 reaches 94.3% under heterogeneous batching.",
                    embedding=v_needle_chunk,
                    bounding_boxes=[[10.0, 10.0, 200.0, 30.0]],
                    token_count=14,
                )
            )
        elif i == 87:
            doc = DocumentModel(
                id=alias_doc_id,
                user_id=graph_user.id,
                folder_id=folder.id,
                title="Efficient Memory Management for LLM Serving with PagedAttention",
                filename=f"paper_{i:03d}.pdf",
                status="ready",
                content_hash=f"hash_p_{i}_{uuid4().hex[:6]}",
                file_size_bytes=1024,
                is_persistent=True,
            )
            docs.append(doc)
            nodes.append(
                GraphNodeModel(
                    id=uuid4(),
                    user_id=graph_user.id,
                    document_id=doc.id,
                    node_type="Paper",
                    canonical_name="pagedattention_vllm",
                    display_name="PagedAttention (vLLM)",
                    embedding=v_other,
                )
            )
            chunks.append(
                DocumentChunkModel(
                    id=uuid4(),
                    user_id=graph_user.id,
                    document_id=doc.id,
                    chunk_index=0,
                    page_number=3,
                    content="PagedAttention eliminates internal KV-cache fragmentation in vLLM.",
                    embedding=v_other,
                    bounding_boxes=[[10.0, 10.0, 200.0, 30.0]],
                    token_count=12,
                )
            )
        else:
            doc = DocumentModel(
                id=uuid4(),
                user_id=graph_user.id,
                folder_id=folder.id,
                title=f"Benchmark Paper {i}",
                filename=f"paper_{i:03d}.pdf",
                status="ready",
                content_hash=f"hash_p_{i}_{uuid4().hex[:6]}",
                file_size_bytes=1024,
                is_persistent=True,
            )
            docs.append(doc)
            is_hub = i < 5
            emb = v_hub if is_hub else v_other
            nodes.append(
                GraphNodeModel(
                    id=uuid4(),
                    user_id=graph_user.id,
                    document_id=doc.id,
                    node_type="Paper",
                    canonical_name=f"benchmark_paper_{i}",
                    display_name=f"Benchmark Paper {i}",
                    embedding=emb,
                )
            )
            if is_hub:
                for sub_idx in range(3):
                    nodes.append(
                        GraphNodeModel(
                            id=uuid4(),
                            user_id=graph_user.id,
                            document_id=doc.id,
                            node_type="Method",
                            canonical_name=f"hub_method_{i}_{sub_idx}",
                            display_name=f"Hub Method {i}-{sub_idx}",
                            embedding=v_hub,
                        )
                    )

    db_session.add_all(docs)
    await db_session.flush()
    db_session.add_all(nodes)
    db_session.add_all(chunks)
    await db_session.commit()

    embedder = _DeterministicEmbedder(
        {
            "needlemetric-x97": v_hub,  # Intentionally matches hub vector so vector-node alone would starve needle!
            "virtual memory paging": v_hub,
        }
    )
    svc = GraphRAGService(embedding_service=embedder)  # type: ignore[arg-type]

    # 1. Needle-in-100-papers: must surface Paper #87 despite 5 hubs matching v_hub
    needle_res = await svc.query_graph(
        db=db_session,
        user_id=graph_user.id,
        query="Which paper reports NeedleMetric-X97 reaching 94.3%?",
        mode="local",
        folder_id=folder.id,
        top_k=5,
        synthesize=False,
    )
    needle_doc_ids = {n.get("document_id") for n in needle_res["subgraph"]["nodes"]}
    assert str(needle_doc_id) in needle_doc_ids
    assert any(
        "NeedleMetric-X97" in ev.get("chunk_text", "") for ev in needle_res["evidence_chunks"]
    )

    # 2. Cross-vocabulary alias query: user asks with "virtual memory paging" (no "PagedAttention" token)
    alias_res = await svc.query_graph(
        db=db_session,
        user_id=graph_user.id,
        query="How does virtual memory paging reduce KV cache fragmentation?",
        mode="local",
        folder_id=folder.id,
        top_k=5,
        synthesize=False,
    )
    alias_doc_ids = {n.get("document_id") for n in alias_res["subgraph"]["nodes"]}
    assert str(alias_doc_id) in alias_doc_ids


@pytest.mark.asyncio
async def test_graph_rag_pre_limit_per_doc_cap_prevents_entity_dense_paper_starvation(
    db_session: AsyncSession,
    graph_user: UserModel,
) -> None:
    """1 entity-dense paper with 35 nodes must not fill candidate pool_limit before diversified_anchors."""
    folder = FolderModel(id=uuid4(), user_id=graph_user.id, name="Dense Pool Guard")
    db_session.add(folder)
    await db_session.flush()

    v_query = _unit_vec(1536, 4)
    dense_doc = DocumentModel(
        id=uuid4(),
        user_id=graph_user.id,
        folder_id=folder.id,
        title="Entity Dense Monograph",
        filename="dense.pdf",
        status="ready",
        content_hash=f"hash_dense_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    target_doc = DocumentModel(
        id=uuid4(),
        user_id=graph_user.id,
        folder_id=folder.id,
        title="Target Needle Paper",
        filename="target.pdf",
        status="ready",
        content_hash=f"hash_target_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    db_session.add_all([dense_doc, target_doc])
    await db_session.flush()

    nodes: list[GraphNodeModel] = [
        GraphNodeModel(
            id=uuid4(),
            user_id=graph_user.id,
            document_id=dense_doc.id,
            node_type="Paper",
            canonical_name="entity_dense_monograph",
            display_name="Entity Dense Monograph",
            embedding=v_query,
        ),
        GraphNodeModel(
            id=uuid4(),
            user_id=graph_user.id,
            document_id=target_doc.id,
            node_type="Paper",
            canonical_name="target_needle_paper_densetoken",
            display_name="Target Needle Paper DenseToken",
            embedding=_unit_vec(1536, 5),
        ),
    ]
    for k in range(35):
        nodes.append(
            GraphNodeModel(
                id=uuid4(),
                user_id=graph_user.id,
                document_id=dense_doc.id,
                node_type="Method",
                canonical_name=f"densetoken_component_{k}",
                display_name=f"DenseToken Component {k}",
                embedding=v_query,
            )
        )

    chunks = [
        DocumentChunkModel(
            id=uuid4(),
            user_id=graph_user.id,
            document_id=dense_doc.id,
            chunk_index=0,
            page_number=1,
            content="DenseToken baseline overview across 35 components.",
            embedding=v_query,
            bounding_boxes=[[10.0, 10.0, 100.0, 20.0]],
            token_count=10,
        ),
        DocumentChunkModel(
            id=uuid4(),
            user_id=graph_user.id,
            document_id=target_doc.id,
            chunk_index=0,
            page_number=4,
            content="Target Needle Paper reports DenseToken latency reduction of 3.2x.",
            embedding=v_query,
            bounding_boxes=[[10.0, 10.0, 100.0, 20.0]],
            token_count=12,
        ),
    ]
    db_session.add_all(nodes)
    db_session.add_all(chunks)
    await db_session.commit()

    embedder = _DeterministicEmbedder({"densetoken": v_query})
    svc = GraphRAGService(embedding_service=embedder)  # type: ignore[arg-type]
    res = await svc.query_graph(
        db=db_session,
        user_id=graph_user.id,
        query="DenseToken",
        mode="local",
        folder_id=folder.id,
        top_k=5,
        synthesize=False,
    )
    surfaced_doc_ids = {n.get("document_id") for n in res["subgraph"]["nodes"]}
    assert str(target_doc.id) in surfaced_doc_ids


@pytest.mark.asyncio
async def test_graph_stage3_clean_abstention_and_recovered_tool_retry_emit_pass(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    graph_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Clean abstention with 0 retrieval hits and recovered tool retry must both emit qc_verdict=PASS."""
    folder = FolderModel(id=uuid4(), user_id=graph_user.id, name="Abstain & Retry Folder")
    db_session.add(folder)
    await db_session.commit()

    from api.deps import get_ai_tracing_service as dep_tracing
    from api.deps import get_graph_rag_service as dep_rag
    from api.main import app

    # 1. Clean abstention when Stage 3 + tools return 0 nodes/chunks
    async def _abstain_stream(*args: Any, **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        yield {
            "event": "delta",
            "data": {"content": "No matching papers found in the active folder scope."},
        }
        yield {
            "event": "done",
            "data": {
                "answer": "No matching papers found in the active folder scope.",
                "status": "completed",
            },
        }

    fake_lf_abs = _FakeLangfuseClient()
    tracer_abs = AITracingService(enabled=False, content_mode="full")
    tracer_abs.client = fake_lf_abs
    rag_abs = GraphRAGService(embedding_service=None, ai_tracing=tracer_abs)
    app.dependency_overrides[dep_tracing] = lambda: tracer_abs
    app.dependency_overrides[dep_rag] = lambda: rag_abs
    try:
        with (
            patch.object(
                rag_abs,
                "query_graph",
                AsyncMock(return_value={"subgraph": {"nodes": []}, "evidence_chunks": []}),
            ),
            patch("api.agents.graph_agent.GraphAgent.stream_chat", side_effect=_abstain_stream),
        ):
            async with async_client.stream(
                "POST",
                "/api/v1/library/graph/chat:stream",
                headers=auth_headers,
                json={"message": "Find nonexistent paper", "folder_id": str(folder.id)},
            ) as resp:
                assert resp.status_code == 200
                await resp.aread()
    finally:
        app.dependency_overrides.pop(dep_tracing, None)
        app.dependency_overrides.pop(dep_rag, None)

    abs_meta = fake_lf_abs.spans[0].updates[-1]["metadata"]
    assert abs_meta["qc_verdict"] == "PASS"

    # 2. Tool error followed by successful retry of the same tool clears failed_tool_keys
    async def _retry_stream(*args: Any, **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        yield {
            "event": "observation",
            "data": {
                "name": "search_knowledge_graph",
                "result": {"status": "error", "error": "retry"},
            },
        }
        yield {
            "event": "observation",
            "data": {
                "name": "search_knowledge_graph",
                "result": {
                    "status": "success",
                    "nodes": [{"id": str(uuid4()), "type": "Concept", "name": "RoPE"}],
                    "edges": [],
                    "evidence_chunks": [],
                },
            },
        }
        yield {"event": "delta", "data": {"content": "Found RoPE after retrying."}}
        yield {
            "event": "done",
            "data": {"answer": "Found RoPE after retrying.", "status": "completed"},
        }

    fake_lf_retry = _FakeLangfuseClient()
    tracer_retry = AITracingService(enabled=False, content_mode="full")
    tracer_retry.client = fake_lf_retry
    rag_retry = GraphRAGService(embedding_service=None, ai_tracing=tracer_retry)
    app.dependency_overrides[dep_tracing] = lambda: tracer_retry
    app.dependency_overrides[dep_rag] = lambda: rag_retry
    try:
        with (
            patch.object(
                rag_retry,
                "query_graph",
                AsyncMock(return_value={"subgraph": {"nodes": []}, "evidence_chunks": []}),
            ),
            patch("api.agents.graph_agent.GraphAgent.stream_chat", side_effect=_retry_stream),
        ):
            async with async_client.stream(
                "POST",
                "/api/v1/library/graph/chat:stream",
                headers=auth_headers,
                json={"message": "Explain RoPE", "folder_id": str(folder.id)},
            ) as resp:
                assert resp.status_code == 200
                await resp.aread()
    finally:
        app.dependency_overrides.pop(dep_tracing, None)
        app.dependency_overrides.pop(dep_rag, None)

    retry_meta = fake_lf_retry.spans[0].updates[-1]["metadata"]
    assert retry_meta["qc_verdict"] == "PASS"
    assert retry_meta["tool_error_count"] == 0
