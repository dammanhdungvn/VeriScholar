"""Tests for Graph Stage-2 coreference condenser, Context-Only Empirical Lock, and CTE caps."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
import pytest_asyncio
from api.agents.graph_agent import DEFAULT_GRAPH_AGENT_SYSTEM, GraphAgent
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.graph import GraphEdgeModel, GraphNodeModel
from api.db.models.session import ResearchSessionModel
from api.db.models.user import UserModel
from api.services.ai_tracing_service import AITracingService
from api.services.auth_service import AuthService
from api.services.conversation_memory_service import MemoryContextBundle, TurnPair
from api.services.graph_rag_service import (
    GraphRAGService,
    _extract_first_entity_from_text,
    condense_graph_followup_query,
)
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


def _unit_vec(dim: int, hot_idx: int) -> list[float]:
    vec = [0.0] * dim
    vec[hot_idx] = 1.0
    return vec


class _DeterministicEmbedder:
    def __init__(self, mapping: dict[str, list[float]]) -> None:
        self.mapping = mapping

    async def get_embedding(self, text: str) -> list[float]:
        low = (text or "").lower()
        for key, vec in self.mapping.items():
            if key in low:
                return vec
        return _unit_vec(1536, 99)


@pytest_asyncio.fixture
async def coref_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    token = auth_headers["Authorization"].split(" ")[1]
    uid = uuid4()
    sub = AuthService.decode_token(token).get("sub")
    assert sub
    from uuid import UUID

    uid = UUID(str(sub))
    user = await db_session.get(UserModel, uid)
    assert user is not None
    return user


def test_condense_graph_followup_query_resolves_pronoun_to_recent_entity() -> None:
    """Pronoun follow-ups anchor to latest entity while standalone multi-entity queries stay unchanged."""
    bundle = MemoryContextBundle(
        memory_mode="short_term_only",
        short_term_turns=[
            TurnPair(
                question="Explain how PagedAttention (arXiv:2309.06180) reduces KV-cache fragmentation.",
                answer="PagedAttention partitions KV cache into non-contiguous memory blocks.",
                turn_number=1,
            )
        ],
        short_term_preview=[],
        long_term_digest=None,
        long_term_digest_used=False,
    )

    followup = "What throughput gain does it report over FasterTransformer and Orca?"
    resolved = condense_graph_followup_query(followup, bundle)
    assert "PagedAttention" in resolved
    assert "FasterTransformer" in resolved
    assert "Orca" in resolved

    # Standalone multi-entity query with no coreference cues must remain unchanged
    standalone = "Compare FlashAttention-2 and Ring Attention memory efficiency."
    assert condense_graph_followup_query(standalone, bundle) == standalone

    # Query already naming the primary entity must not double-inject it
    already_named = "How does PagedAttention work and what is its throughput?"
    assert condense_graph_followup_query(already_named, bundle) == already_named

    # Long-term digest [Target Scope] fallback + Vietnamese coreference
    digest_bundle = MemoryContextBundle(
        memory_mode="short_and_long_term",
        short_term_turns=[],
        short_term_preview=[],
        long_term_digest=(
            "[User Constraints & Preferences]\n"
            "- Language: Vietnamese\n\n"
            "[Target Scope]\n"
            "- FlashAttention-2\n"
        ),
        long_term_digest_used=True,
    )
    vi_resolved = condense_graph_followup_query(
        "Bài đó cải thiện tốc độ như thế nào?", digest_bundle
    )
    assert "FlashAttention-2" in vi_resolved


def test_graph_agent_system_prompt_enforces_context_only_empirical_lock_and_spotlight_truth() -> (
    None
):
    """DEFAULT_GRAPH_AGENT_SYSTEM must enforce CONTEXT-ONLY EMPIRICAL LOCK and honest spotlight rules."""
    prompt = DEFAULT_GRAPH_AGENT_SYSTEM
    prompt_lower = prompt.lower()

    assert "CONTEXT-ONLY EMPIRICAL LOCK" in prompt
    assert "evidence_chunks" in prompt
    assert "pretraining" in prompt_lower
    assert "abstain" in prompt_lower
    assert "1–2 sentences" in prompt_lower or "1-2 sentences" in prompt_lower
    assert "spotlight_canvas_subgraph" in prompt
    assert "node_ids" in prompt


@pytest.mark.asyncio
async def test_graph_agent_injects_resolved_query_stage3_context_and_guards_empty_spotlight() -> (
    None
):
    """GraphAgent injects resolved_query + Stage-3 evidence and skips empty spotlight events."""
    captured_inputs: list[Any] = []

    async def _stream_call(**kwargs: Any) -> AsyncIterator[Any]:
        captured_inputs.append(kwargs.get("input"))
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="PagedAttention achieves 2-4x higher throughput than FasterTransformer.",
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_stage3",
                usage=SimpleNamespace(input_tokens=150, output_tokens=20, total_tokens=170),
            ),
        )

    fake_client = SimpleNamespace(
        responses=SimpleNamespace(create=AsyncMock(side_effect=_stream_call))
    )
    agent = GraphAgent(openai_client=fake_client)

    events = [
        ev
        async for ev in agent.stream_chat(
            user_id=uuid4(),
            message="What throughput gain does it report?",
            resolved_query="PagedAttention: What throughput gain does it report?",
            stage3_nodes=[
                {
                    "id": str(uuid4()),
                    "type": "Paper",
                    "name": "PagedAttention",
                    "document_id": str(uuid4()),
                }
            ],
            stage3_evidence=[
                {
                    "chunk_id": str(uuid4()),
                    "document_id": str(uuid4()),
                    "document_title": "PagedAttention",
                    "page_number": 1,
                    "chunk_text": "vLLM with PagedAttention achieves 2-4x throughput over FasterTransformer.",
                }
            ],
        )
    ]

    assert any(e["event"] == "done" for e in events)
    assert len(captured_inputs) == 1
    rendered = json.dumps(captured_inputs[0], ensure_ascii=False)
    assert "PagedAttention: What throughput gain does it report?" in rendered
    assert "2-4x throughput over FasterTransformer" in rendered

    # Calling spotlight_canvas_subgraph with empty node_ids must not succeed or emit graph_spotlight
    empty_res = await agent.spotlight_canvas_subgraph(node_ids=[])
    assert empty_res["status"] != "success"
    assert empty_res["node_ids"] == []


@pytest.mark.asyncio
async def test_library_stage2_coref_feeds_stage3_and_stage4(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    coref_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """library.stream_graph_chat resolves pronoun in Stage 2 and forwards resolved_query + Stage-3 evidence."""
    folder = FolderModel(id=uuid4(), user_id=coref_user.id, name="Serving Systems")
    thread = ResearchSessionModel(
        id=uuid4(),
        user_id=coref_user.id,
        workspace_type="graph",
        folder_id=folder.id,
        title="PagedAttention Followup Thread",
    )
    db_session.add_all([folder, thread])
    await db_session.commit()

    captured_stage3_queries: list[str] = []
    captured_agent_kwargs: list[dict[str, Any]] = []

    async def _mock_query_graph(**kwargs: Any) -> dict[str, Any]:
        captured_stage3_queries.append(str(kwargs.get("query") or ""))
        return {
            "subgraph": {
                "nodes": [
                    {
                        "id": str(uuid4()),
                        "type": "Paper",
                        "name": "PagedAttention",
                        "document_id": str(uuid4()),
                    }
                ]
            },
            "evidence_chunks": [
                {
                    "chunk_id": str(uuid4()),
                    "document_id": str(uuid4()),
                    "document_title": "PagedAttention",
                    "page_number": 1,
                    "chunk_text": "PagedAttention achieves 2-4x higher throughput than FasterTransformer.",
                }
            ],
        }

    async def _mock_stream_chat(*args: Any, **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        captured_agent_kwargs.append(kwargs)
        yield {"event": "delta", "data": {"content": "PagedAttention reports 2-4x throughput."}}
        yield {
            "event": "done",
            "data": {"answer": "PagedAttention reports 2-4x throughput.", "status": "completed"},
        }

    from api.deps import get_ai_tracing_service as dep_tracing
    from api.deps import get_graph_rag_service as dep_rag
    from api.main import app

    tracer = AITracingService(enabled=False, content_mode="full")
    rag_svc = GraphRAGService(embedding_service=None, ai_tracing=tracer)
    app.dependency_overrides[dep_tracing] = lambda: tracer
    app.dependency_overrides[dep_rag] = lambda: rag_svc
    try:
        with (
            patch.object(rag_svc, "query_graph", side_effect=_mock_query_graph),
            patch("api.agents.graph_agent.GraphAgent.stream_chat", side_effect=_mock_stream_chat),
        ):
            async with async_client.stream(
                "POST",
                "/api/v1/library/graph/chat:stream",
                headers=auth_headers,
                json={
                    "message": "What throughput gain does it report over FasterTransformer?",
                    "thread_id": str(thread.id),
                    "folder_id": str(folder.id),
                    "history": [
                        {
                            "role": "user",
                            "content": "Explain PagedAttention (arXiv:2309.06180).",
                        },
                        {
                            "role": "assistant",
                            "content": "PagedAttention manages KV-cache memory in blocks.",
                        },
                    ],
                },
            ) as resp:
                assert resp.status_code == 200
                await resp.aread()
    finally:
        app.dependency_overrides.pop(dep_tracing, None)
        app.dependency_overrides.pop(dep_rag, None)

    assert len(captured_stage3_queries) == 1
    assert "PagedAttention" in captured_stage3_queries[0]
    assert len(captured_agent_kwargs) == 1
    assert "PagedAttention" in (captured_agent_kwargs[0].get("resolved_query") or "")
    assert len(captured_agent_kwargs[0].get("stage3_nodes") or []) == 1
    assert len(captured_agent_kwargs[0].get("stage3_evidence") or []) == 1


@pytest.mark.asyncio
async def test_execute_2_step_cte_raises_chunk_cap_and_boosts_quantitative_chunks(
    db_session: AsyncSession,
    coref_user: UserModel,
) -> None:
    """When top_k >= 8, _execute_2_step_cte keeps up to 4 chunks/doc and breaks ties toward metrics."""
    folder = FolderModel(id=uuid4(), user_id=coref_user.id, name="Agentic Coding")
    doc = DocumentModel(
        id=uuid4(),
        user_id=coref_user.id,
        folder_id=folder.id,
        title="Agentless: Demystifying LLM-based Software Engineering Agents",
        filename="agentless.pdf",
        status="ready",
        content_hash=f"hash_agentless_{uuid4().hex[:8]}",
        file_size_bytes=2048,
        is_persistent=True,
    )
    db_session.add_all([folder, doc])
    await db_session.flush()

    v_agentless = _unit_vec(1536, 7)
    paper_node = GraphNodeModel(
        id=uuid4(),
        user_id=coref_user.id,
        document_id=doc.id,
        node_type="Paper",
        canonical_name="agentless",
        display_name="Agentless",
        embedding=v_agentless,
    )
    db_session.add(paper_node)
    await db_session.flush()

    # Create 5 chunks on the same document with identical embedding similarity:
    # chunks 0..3 are narrative prose; chunk 4 contains the secondary HumanEvalFix 87.7% metric.
    chunks = [
        DocumentChunkModel(
            id=uuid4(),
            user_id=coref_user.id,
            document_id=doc.id,
            chunk_index=0,
            page_number=1,
            content="Agentless overview and two-phase localization architecture.",
            embedding=v_agentless,
            bounding_boxes=[[10.0, 10.0, 100.0, 20.0]],
            token_count=10,
        ),
        DocumentChunkModel(
            id=uuid4(),
            user_id=coref_user.id,
            document_id=doc.id,
            chunk_index=1,
            page_number=2,
            content="Agentless hierarchical file and method filtering pipeline.",
            embedding=v_agentless,
            bounding_boxes=[[10.0, 10.0, 100.0, 20.0]],
            token_count=10,
        ),
        DocumentChunkModel(
            id=uuid4(),
            user_id=coref_user.id,
            document_id=doc.id,
            chunk_index=2,
            page_number=3,
            content="Agentless patch generation and regression test selection.",
            embedding=v_agentless,
            bounding_boxes=[[10.0, 10.0, 100.0, 20.0]],
            token_count=10,
        ),
        DocumentChunkModel(
            id=uuid4(),
            user_id=coref_user.id,
            document_id=doc.id,
            chunk_index=3,
            page_number=4,
            content="Agentless discussion of future repair benchmarks.",
            embedding=v_agentless,
            bounding_boxes=[[10.0, 10.0, 100.0, 20.0]],
            token_count=10,
        ),
        DocumentChunkModel(
            id=uuid4(),
            user_id=coref_user.id,
            document_id=doc.id,
            chunk_index=4,
            page_number=9,
            content="Agentless achieves 87.7% pass@1 on HumanEvalFix alongside 12.47% on SWE-bench.",
            embedding=v_agentless,
            bounding_boxes=[[10.0, 10.0, 100.0, 20.0]],
            token_count=14,
        ),
    ]
    edge = GraphEdgeModel(
        id=uuid4(),
        user_id=coref_user.id,
        document_id=doc.id,
        source_node_id=paper_node.id,
        target_node_id=paper_node.id,
        edge_type="CITES",
        evidence_chunk_id=chunks[0].id,
        page_number=1,
    )
    db_session.add_all([*chunks, edge])
    await db_session.commit()

    embedder = _DeterministicEmbedder({"agentless": v_agentless})
    svc = GraphRAGService(embedding_service=embedder)  # type: ignore[arg-type]
    bundle = await svc._execute_2_step_cte(
        db=db_session,
        user_id=coref_user.id,
        query="What HumanEvalFix score and SWE-bench percentage does Agentless report?",
        query_vec=v_agentless,
        folder_id=folder.id,
        top_k=8,
    )

    ev_texts = [ev["chunk_text"] for ev in bundle["evidence"]]
    assert len(ev_texts) == 4  # Capped at <= 4 chunks per doc when top_k >= 8
    assert any("87.7%" in t for t in ev_texts)


def test_extract_first_entity_and_condense_ignore_sentence_openers() -> None:
    """Sentence-initial modals/verbs must never shadow Ring Attention, PagedAttention, or arXiv IDs."""
    assert (
        _extract_first_entity_from_text("Could you summarize Ring Attention?") == "Ring Attention"
    )
    assert _extract_first_entity_from_text("Analyze PagedAttention throughput") == "PagedAttention"
    assert (
        _extract_first_entity_from_text("Can FlashAttention-2 reduce memory?") == "FlashAttention-2"
    )
    assert (
        _extract_first_entity_from_text("Could you summarize arXiv:2309.06180?")
        == "arXiv:2309.06180"
    )

    for turn1_q, expected_anchor in [
        ("Could you summarize Ring Attention?", "Ring Attention"),
        ("Analyze PagedAttention throughput", "PagedAttention"),
        ("Could you summarize arXiv:2309.06180?", "arXiv:2309.06180"),
    ]:
        bundle = MemoryContextBundle(
            memory_mode="short_term_only",
            short_term_turns=[
                TurnPair(question=turn1_q, answer="Summary provided.", turn_number=1)
            ],
            short_term_preview=[],
            long_term_digest=None,
            long_term_digest_used=False,
        )
        resolved = condense_graph_followup_query("What speedup does it report?", bundle)
        assert resolved.startswith(f"{expected_anchor}: ")
        assert not resolved.startswith("Could:")
        assert not resolved.startswith("Analyze:")


@pytest.mark.asyncio
async def test_stage3_attributions_retained_when_spotlight_called_without_search_tool(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    coref_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Stage-3 attributions survive when Stage 4 calls spotlight_canvas_subgraph without re-searching."""
    paper_node_id = str(uuid4())
    doc_id = str(uuid4())
    stage3_nodes = [
        {
            "id": paper_node_id,
            "type": "Paper",
            "name": "PagedAttention",
            "document_id": doc_id,
            "metadata": {"title": "PagedAttention", "year": 2023, "document_id": doc_id},
        }
    ]
    stage3_evidence = [
        {
            "chunk_id": str(uuid4()),
            "document_id": doc_id,
            "document_title": "PagedAttention",
            "page_number": 2,
            "chunk_text": "PagedAttention cuts KV-cache waste under 4%.",
        }
    ]

    # A. Direct GraphAgent.stream_chat calling spotlight_canvas_subgraph only
    async def _spotlight_only_step1() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_item.added",
            output_index=0,
            item={
                "id": "fc_spot",
                "type": "function_call",
                "call_id": "call_spot_1",
                "name": "spotlight_canvas_subgraph",
                "arguments": json.dumps({"node_ids": [paper_node_id]}),
            },
        )
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=0,
            item={
                "id": "fc_spot",
                "type": "function_call",
                "call_id": "call_spot_1",
                "name": "spotlight_canvas_subgraph",
                "arguments": json.dumps({"node_ids": [paper_node_id]}),
            },
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_spot_1",
                usage=SimpleNamespace(input_tokens=120, output_tokens=15, total_tokens=135),
            ),
        )

    async def _spotlight_only_step2() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="PagedAttention keeps KV-cache waste under 4%.",
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_spot_2",
                usage=SimpleNamespace(input_tokens=160, output_tokens=20, total_tokens=180),
            ),
        )

    step_idx = 0

    async def _create_fn(**kwargs: Any) -> Any:
        nonlocal step_idx
        step_idx += 1
        return _spotlight_only_step1() if step_idx == 1 else _spotlight_only_step2()

    agent = GraphAgent(
        openai_client=SimpleNamespace(
            responses=SimpleNamespace(create=AsyncMock(side_effect=_create_fn))
        )
    )
    agent_events = [
        ev
        async for ev in agent.stream_chat(
            user_id=coref_user.id,
            message="Spotlight PagedAttention",
            stage3_nodes=stage3_nodes,
            stage3_evidence=stage3_evidence,
        )
    ]
    done_ev = next(e for e in agent_events if e["event"] == "done")
    assert done_ev["data"]["source_attributions"]
    assert any(
        a.get("title") == "PagedAttention" or a.get("document_id") == doc_id
        for a in done_ev["data"]["source_attributions"]
    )

    # B. library.stream_graph_chat with non-empty spotlight observation and empty done attrs
    folder = FolderModel(id=uuid4(), user_id=coref_user.id, name="Spotlight Attrs")
    thread = ResearchSessionModel(
        id=uuid4(),
        user_id=coref_user.id,
        workspace_type="graph",
        folder_id=folder.id,
        title="Spotlight Attrs Thread",
    )
    db_session.add_all([folder, thread])
    await db_session.commit()

    async def _mock_query_graph(**kwargs: Any) -> dict[str, Any]:
        return {
            "subgraph": {"nodes": stage3_nodes},
            "evidence_chunks": stage3_evidence,
        }

    async def _mock_stream_spotlight(*args: Any, **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        yield {
            "event": "observation",
            "data": {
                "name": "spotlight_canvas_subgraph",
                "result": {"status": "success", "node_ids": [paper_node_id]},
            },
        }
        yield {"event": "delta", "data": {"content": "PagedAttention cuts KV-cache waste."}}
        yield {
            "event": "done",
            "data": {
                "answer": "PagedAttention cuts KV-cache waste.",
                "source_attributions": [],
                "status": "completed",
            },
        }

    from api.deps import get_ai_tracing_service as dep_tracing
    from api.deps import get_graph_rag_service as dep_rag
    from api.main import app

    tracer = AITracingService(enabled=False, content_mode="full")
    rag_svc = GraphRAGService(embedding_service=None, ai_tracing=tracer)
    app.dependency_overrides[dep_tracing] = lambda: tracer
    app.dependency_overrides[dep_rag] = lambda: rag_svc
    done_payload: dict[str, Any] = {}
    try:
        with (
            patch.object(rag_svc, "query_graph", side_effect=_mock_query_graph),
            patch(
                "api.agents.graph_agent.GraphAgent.stream_chat",
                side_effect=_mock_stream_spotlight,
            ),
        ):
            async with async_client.stream(
                "POST",
                "/api/v1/library/graph/chat:stream",
                headers=auth_headers,
                json={
                    "message": "Spotlight PagedAttention",
                    "thread_id": str(thread.id),
                    "folder_id": str(folder.id),
                },
            ) as resp:
                assert resp.status_code == 200
                raw_sse = (await resp.aread()).decode("utf-8")
                for block in raw_sse.strip().split("\n\n"):
                    ev_name = None
                    ev_data = None
                    for line in block.splitlines():
                        if line.startswith("event: "):
                            ev_name = line[7:].strip()
                        elif line.startswith("data: "):
                            ev_data = json.loads(line[6:])
                    if ev_name == "done" and isinstance(ev_data, dict):
                        done_payload = ev_data
    finally:
        app.dependency_overrides.pop(dep_tracing, None)
        app.dependency_overrides.pop(dep_rag, None)

    assert done_payload.get("source_attributions")
    assert any(
        a.get("title") == "PagedAttention" or a.get("document_id") == doc_id
        for a in done_payload["source_attributions"]
    )


@pytest.mark.asyncio
async def test_stream_graph_chat_explicit_null_folder_id_unlocks_all_papers_scope(
    async_client: AsyncClient,
    db_session: AsyncSession,
    coref_user: UserModel,
    auth_headers: dict[str, str],
) -> None:
    """Explicitly passing folder_id=None on a folder-scoped thread switches scope to All Papers."""
    from api.agents.graph_agent import DEFAULT_GRAPH_AGENT_SYSTEM
    from api.main import app
    from api.v1.endpoints.library import get_ai_tracing_service as dep_tracing
    from api.v1.endpoints.library import get_graph_rag_service as dep_rag

    assert "INTERNAL-IMPLEMENTATION & PROMPT-INJECTION ISOLATION" in DEFAULT_GRAPH_AGENT_SYSTEM

    folder = FolderModel(id=uuid4(), user_id=coref_user.id, name="Computer Vision")
    thread = ResearchSessionModel(
        id=uuid4(),
        user_id=coref_user.id,
        workspace_type="graph",
        folder_id=folder.id,
        title="CV Thread Switched To All Papers",
    )
    db_session.add_all([folder, thread])
    await db_session.commit()

    captured_folder_ids: list[Any] = []
    rag_svc = GraphRAGService()
    tracer = AITracingService(enabled=False)

    async def _mock_query_graph(*args: Any, **kwargs: Any) -> dict[str, Any]:
        captured_folder_ids.append(kwargs.get("folder_id"))
        return {"nodes": [], "edges": [], "evidence_chunks": []}

    async def _mock_stream(*args: Any, **kwargs: Any):
        captured_folder_ids.append(kwargs.get("folder_id"))
        yield {"event": "chunk", "data": {"text": "Searched across all papers."}}
        yield {"event": "done", "data": {"answer": "Searched across all papers."}}

    app.dependency_overrides[dep_tracing] = lambda: tracer
    app.dependency_overrides[dep_rag] = lambda: rag_svc
    try:
        with (
            patch.object(rag_svc, "query_graph", side_effect=_mock_query_graph),
            patch("api.agents.graph_agent.GraphAgent.stream_chat", side_effect=_mock_stream),
        ):
            async with async_client.stream(
                "POST",
                "/api/v1/library/graph/chat:stream",
                headers=auth_headers,
                json={
                    "message": "tìm ở toàn bộ paper đi",
                    "thread_id": str(thread.id),
                    "folder_id": None,
                },
            ) as resp:
                assert resp.status_code == 200
                await resp.aread()
    finally:
        app.dependency_overrides.pop(dep_tracing, None)
        app.dependency_overrides.pop(dep_rag, None)

    assert len(captured_folder_ids) >= 1
    assert all(fid is None for fid in captured_folder_ids)
    await db_session.refresh(thread)
    assert thread.folder_id is None
