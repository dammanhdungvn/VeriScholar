"""Integration and synthesis verification tests for Knowledge Graph & GraphAgent on 100-paper corpus."""

from __future__ import annotations

import json
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from api.agents.graph_agent import GraphAgent
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


def _build_streaming_generator(chunks: list[Any]):
    """Helper to create an async generator from a list of chunks."""

    async def _gen():
        for chunk in chunks:
            yield chunk

    return _gen()


def _make_responses_function_call_chunks(call_id: str, name: str, arguments: str):
    """Create chunks representing an OpenAI Responses API function call."""
    item = MagicMock(type="function_call")
    item.call_id = call_id
    item.name = name
    item.arguments = arguments
    chunk_added = MagicMock(type="response.output_item.added", item=item)
    chunk_args = MagicMock(type="response.function_call_arguments.delta", delta=arguments)
    chunk_args_done = MagicMock(type="response.function_call_arguments.done", arguments=arguments)
    chunk_item_done = MagicMock(type="response.output_item.done", item=item)
    return [chunk_added, chunk_args, chunk_args_done, chunk_item_done]


def _make_responses_text_chunks(text: str, reasoning: str = ""):
    """Create chunks representing reasoning and final text in Responses API."""
    chunks = []
    if reasoning:
        chunks.append(MagicMock(type="response.reasoning_text.delta", delta=reasoning))
    chunks.append(MagicMock(type="response.output_text.delta", delta=text))
    chunks.append(
        MagicMock(
            type="response.completed",
            response=MagicMock(usage={"total_tokens": 128}, id="resp_done_kg"),
        )
    )
    return chunks


@pytest.mark.asyncio
async def test_library_graph_scaling_on_seeded_100_papers(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Verify /api/v1/library/graph responds within latency threshold on 100-paper corpus."""
    user_id = UUID("86e50ea5-fb9b-4aff-a1ae-319857e6c8a4")
    user = await db_session.get(UserModel, user_id)
    if not user:
        # Fallback to querying by email
        stmt = select(UserModel).where(UserModel.email == "dungdam.gg15@gmail.com")
        user = (await db_session.execute(stmt)).scalar_one_or_none()

    if not user:
        user = UserModel(
            id=user_id,
            email="dungdam.gg15@gmail.com",
            full_name="TS. Đàm Mạnh Dũng",
            hashed_password=AuthService.hash_password("ScholarDev@123456"),
            is_active=True,
            is_verified=True,
            role="researcher",
        )
        db_session.add(user)
        await db_session.flush()

    assert user is not None, "Target user dungdam.gg15@gmail.com must exist in database"

    # Self-heal 100-paper graph if running against clean isolated database
    from api.db.models.graph import GraphNodeModel
    from api.scripts.seed_large_library import seed_large_library_for_user
    from sqlalchemy import func

    node_count_stmt = select(func.count(GraphNodeModel.id)).where(GraphNodeModel.user_id == user.id)
    node_count = await db_session.scalar(node_count_stmt) or 0
    if node_count < 100:
        await seed_large_library_for_user(db_session, user.id)

    auth_service = AuthService(db=db_session)
    tokens = auth_service.create_tokens_for_user(user)
    token = tokens.access_token

    t_start = time.perf_counter()
    response = await async_client.get(
        "/api/v1/library/graph",
        headers={"Authorization": f"Bearer {token}"},
    )
    duration_ms = (time.perf_counter() - t_start) * 1000.0

    assert response.status_code == 200, (
        f"Expected 200 OK, got {response.status_code}: {response.text}"
    )
    payload = response.json()
    assert payload.get("success") is True

    data = payload.get("data", {})
    total_nodes = data.get("total_nodes", 0)
    total_edges = data.get("total_edges", 0)
    nodes = data.get("nodes", [])
    edges = data.get("edges", [])

    assert total_nodes >= 100, f"Expected >= 100 nodes, got {total_nodes}"
    assert total_edges >= 100, f"Expected >= 100 citation edges, got {total_edges}"
    assert len(nodes) >= 100, f"Expected node list length >= 100, got {len(nodes)}"
    assert len(edges) >= 100, f"Expected edge list length >= 100, got {len(edges)}"

    # Ensure latency is within acceptable performance bounds (< 2500ms even under test instrumentation)
    assert duration_ms < 2500, (
        f"Library graph query latency {duration_ms:.2f}ms exceeds 2500ms budget"
    )


@pytest.mark.asyncio
async def test_graph_agent_evolution_synthesis_multi_hop():
    """Verify GraphAgent traces conceptual evolution from Attention to MoE across library."""
    mock_graph_rag = MagicMock()
    mock_graph_rag.query_graph = AsyncMock(
        return_value={
            "status": "success",
            "subgraph": {
                "nodes": [
                    {
                        "id": "node_attn",
                        "label": "Attention Is All You Need (Vaswani et al., 2017)",
                    },
                    {
                        "id": "node_switch",
                        "label": "Switch Transformers: Scaling to Trillion Parameters (Fedus et al., 2021)",
                    },
                    {"id": "node_mixtral", "label": "Mixtral of Experts (Jiang et al., 2024)"},
                ],
                "edges": [
                    {"source": "node_switch", "target": "node_attn", "relationship": "CITES"},
                    {"source": "node_mixtral", "target": "node_switch", "relationship": "EXTENDS"},
                ],
            },
            "answer": "Evolution traces from standard Multi-Head Attention to Sparse Mixture-of-Experts routing.",
        }
    )

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    call_chunks = _make_responses_function_call_chunks(
        call_id="call_evolution_1",
        name="search_knowledge_graph",
        arguments='{"query": "Evolution from Attention to Sparse Mixture of Experts", "mode": "hybrid"}',
    )
    synthesis_text = (
        "Based on the library knowledge graph, the trajectory begins with dense self-attention "
        "in [[Attention Is All You Need]], scaling up to sparse conditionally-activated routing "
        "in [[Switch Transformers]] and practical high-throughput routing in [[Mixtral of Experts]]. "
        "[Cite:Vaswani2017][Cite:Fedus2021][Cite:Jiang2024]"
    )
    done_chunks = _make_responses_text_chunks(
        text=synthesis_text,
        reasoning="I will query the graph for citation chains connecting Attention to modern MoE architectures.",
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            _build_streaming_generator(call_chunks),
            _build_streaming_generator(done_chunks),
        ]
    )

    agent = GraphAgent(graph_rag_service=mock_graph_rag, openai_client=mock_openai)
    events: list[dict[str, Any]] = []

    async for ev in agent.stream_chat(
        user_id=UUID("86e50ea5-fb9b-4aff-a1ae-319857e6c8a4"),
        message="Explain the evolution from Attention to modern Sparse Mixture of Experts across the papers in the library.",
        db=MagicMock(),
    ):
        events.append(ev)

    event_names = [e.get("event") for e in events]
    assert "tool_call" in event_names
    assert "observation" in event_names
    assert "delta" in event_names
    assert "done" in event_names

    tc = next(e for e in events if e.get("event") == "tool_call")
    assert tc["data"]["name"] == "search_knowledge_graph"

    full_output = "".join(e["data"]["content"] for e in events if e.get("event") == "delta")
    assert "Attention Is All You Need" in full_output
    assert "Switch Transformers" in full_output or "Mixtral of Experts" in full_output
    assert "[Cite:" in full_output or "[[" in full_output


@pytest.mark.asyncio
async def test_graph_agent_research_gap_synthesis():
    """Verify GraphAgent detects and explains quadratic memory and KV-cache bottlenecks."""
    mock_graph_rag = MagicMock()
    mock_graph_rag.query_graph = AsyncMock(
        return_value={
            "status": "success",
            "subgraph": {
                "nodes": [
                    {"id": "node_flash", "label": "FlashAttention (Dao et al., 2022)"},
                    {
                        "id": "node_mamba",
                        "label": "Mamba: Linear-Time Sequence Modeling (Gu et al., 2023)",
                    },
                ],
                "edges": [],
            },
            "answer": "Identified O(N^2) quadratic memory bottleneck and high KV cache footprint during autoregression.",
        }
    )

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    call_chunks = _make_responses_function_call_chunks(
        call_id="call_gaps_1",
        name="search_knowledge_graph",
        arguments='{"query": "linear attention KV-cache compression memory bottlenecks", "mode": "hybrid"}',
    )
    synthesis_text = (
        "Key research gaps centered in the literature:\n"
        "1. Quadratic Memory Scaling: Standard self-attention incurs O(N^2) activation memory overhead.\n"
        "2. KV-Cache Memory Wall: Autoregressive decoding consumes vast GPU HBM bandwidth for key-value states."
    )
    done_chunks = _make_responses_text_chunks(
        text=synthesis_text,
        reasoning="Analyzing memory bottlenecks and KV-cache constraints across attention architectures.",
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            _build_streaming_generator(call_chunks),
            _build_streaming_generator(done_chunks),
        ]
    )

    agent = GraphAgent(graph_rag_service=mock_graph_rag, openai_client=mock_openai)
    events: list[dict[str, Any]] = []

    async for ev in agent.stream_chat(
        user_id=UUID("86e50ea5-fb9b-4aff-a1ae-319857e6c8a4"),
        message="What are the key open bottlenecks in linear attention and KV-cache compression?",
        db=MagicMock(),
    ):
        events.append(ev)

    full_output = "".join(e["data"]["content"] for e in events if e.get("event") == "delta")
    assert "Quadratic Memory" in full_output or "O(N^2)" in full_output
    assert "KV-Cache" in full_output or "memory" in full_output.lower()


@pytest.mark.asyncio
async def test_graph_rag_research_gaps_endpoint(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Verify /api/v1/wiki/gaps endpoint synthesizes research gaps on 100-paper corpus."""
    user_id = UUID("86e50ea5-fb9b-4aff-a1ae-319857e6c8a4")
    user = await db_session.get(UserModel, user_id)
    if not user:
        stmt = select(UserModel).where(UserModel.email == "dungdam.gg15@gmail.com")
        user = (await db_session.execute(stmt)).scalar_one_or_none()

    if not user:
        user = UserModel(
            id=user_id,
            email="dungdam.gg15@gmail.com",
            full_name="TS. Đàm Mạnh Dũng",
            hashed_password=AuthService.hash_password("ScholarDev@123456"),
            is_active=True,
            is_verified=True,
            role="researcher",
        )
        db_session.add(user)
        await db_session.flush()

    assert user is not None, "Target user dungdam.gg15@gmail.com must exist in database"

    from api.db.models.document import DocumentModel
    from api.scripts.seed_large_library import seed_large_library_for_user

    doc_count_stmt = select(func.count(DocumentModel.id)).where(DocumentModel.user_id == user.id)
    doc_count = await db_session.scalar(doc_count_stmt) or 0
    if doc_count < 10:
        await seed_large_library_for_user(db_session, user.id)

    auth_service = AuthService(db=db_session)
    tokens = auth_service.create_tokens_for_user(user)
    token = tokens.access_token

    # 1. Test GET /api/v1/wiki/gaps
    response = await async_client.get(
        "/api/v1/wiki/gaps",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200, (
        f"Expected 200 OK, got {response.status_code}: {response.text}"
    )

    payload = response.json()
    assert payload.get("success") is True
    data = payload.get("data", {})
    frontiers = data.get("unsolved_frontiers") or data.get("gaps") or []

    assert len(frontiers) > 0, "Expected non-empty list of research gaps / unsolved frontiers"

    for gap in frontiers:
        # Verify category / domain
        category = gap.get("category") or gap.get("domain")
        assert category, f"Research gap missing category or domain: {gap}"

        # Verify identified bottleneck
        bottleneck = gap.get("bottleneck") or gap.get("bottleneck_description")
        assert bottleneck, f"Research gap missing bottleneck description: {gap}"

        # Verify linked document citations
        citations = gap.get("citations") or gap.get("acknowledged_by")
        assert isinstance(citations, list) and len(citations) > 0, (
            f"Research gap missing linked document citations: {gap}"
        )

    # 2. Test POST /api/v1/wiki/gaps with focused query
    post_resp = await async_client.post(
        "/api/v1/wiki/gaps",
        headers={"Authorization": f"Bearer {token}"},
        json={"query": "KV-cache compression and long-context scaling"},
    )
    assert post_resp.status_code == 200
    post_payload = post_resp.json()
    assert post_payload.get("success") is True
    post_data = post_payload.get("data", {})
    assert len(post_data.get("unsolved_frontiers", [])) > 0


@pytest.mark.asyncio
async def test_graph_agent_arxiv_expansion_tool():
    """Verify GraphAgent invokes search_arxiv tool to discover preprints expanding on library nodes."""
    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    call_chunks = _make_responses_function_call_chunks(
        call_id="call_arxiv_expansion_1",
        name="search_arxiv",
        arguments='{"query": "linear attention state space models Mamba 2"}',
    )
    synthesis_text = (
        "Discovered recent candidate preprints expanding upon library sequence models:\n"
        "1. [[Transformers are SSMs: Generalized Models and Efficient Algorithms]] (Dao & Gu, 2024) [arXiv:2405.21060]: "
        "Unifies structured state space duality with multi-head linear attention.\n"
        "2. [[Mamba-2]] explores state space duality and multi-head attention equivalence."
    )
    done_chunks = _make_responses_text_chunks(
        text=synthesis_text,
        reasoning="User requested recent preprints expanding on linear attention; invoking search_arxiv tool.",
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            _build_streaming_generator(call_chunks),
            _build_streaming_generator(done_chunks),
        ]
    )

    agent = GraphAgent(openai_client=mock_openai)

    # Mock search_academic_web_arxiv to return realistic mock arXiv preprints
    mock_papers = [
        {
            "title": "Transformers are SSMs: Generalized Models and Efficient Algorithms",
            "authors": ["Tri Dao", "Albert Gu"],
            "publication_year": 2024,
            "arxiv_id": "2405.21060",
            "doi": None,
            "abstract": "We develop a theoretical framework connecting state space models and attention.",
            "pdf_url": "https://arxiv.org/pdf/2405.21060.pdf",
            "venue": "arXiv preprint",
        }
    ]
    agent.search_academic_web_arxiv = AsyncMock(
        return_value={
            "status": "success",
            "query": "linear attention state space models Mamba 2",
            "count": len(mock_papers),
            "papers": mock_papers,
        }
    )

    events: list[dict[str, Any]] = []
    async for ev in agent.stream_chat(
        user_id=UUID("86e50ea5-fb9b-4aff-a1ae-319857e6c8a4"),
        message="Discover recent preprints on arXiv expanding on our linear attention and state space model nodes.",
        db=MagicMock(),
    ):
        events.append(ev)

    event_names = [e.get("event") for e in events]
    assert "tool_call" in event_names, f"Expected 'tool_call' in events: {event_names}"
    assert "observation" in event_names, f"Expected 'observation' in events: {event_names}"
    assert "delta" in event_names, f"Expected 'delta' in events: {event_names}"
    assert "done" in event_names, f"Expected 'done' in events: {event_names}"

    # Verify tool_call payload
    tc = next(e for e in events if e.get("event") == "tool_call")
    assert tc["data"]["name"] == "search_arxiv"
    assert "linear attention" in tc["data"]["arguments"].get("query", "")

    # Verify observation payload
    obs = next(e for e in events if e.get("event") == "observation")
    assert obs["data"]["name"] == "search_arxiv"
    assert obs["data"]["result"]["status"] == "success"
    assert len(obs["data"]["result"]["papers"]) >= 1

    # Verify delta text
    full_output = "".join(e["data"]["content"] for e in events if e.get("event") == "delta")
    assert "Transformers are SSMs" in full_output or "2405.21060" in full_output

    # Verify done payload
    done_ev = next(e for e in events if e.get("event") == "done")
    assert done_ev["data"]["status"] == "completed"


@pytest.mark.asyncio
async def test_graph_agent_multi_hop_subgraph_spotlight():
    """Verify GraphAgent generates spotlight node/edge IDs to highlight relevant pathways on canvas."""
    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    highlighted_nodes = [
        "node_vaswani_2017",
        "node_devlin_2018_bert",
        "node_radford_2019_gpt2",
        "node_fedus_2021_switch",
        "node_touvron_2023_llama",
    ]
    highlighted_edges = [
        "edge_bert_cites_vaswani",
        "edge_gpt2_cites_vaswani",
        "edge_switch_extends_vaswani",
        "edge_llama_extends_gpt2",
    ]
    path_order = [
        "node_vaswani_2017",
        "node_radford_2019_gpt2",
        "node_touvron_2023_llama",
    ]

    call_chunks = _make_responses_function_call_chunks(
        call_id="call_spotlight_pathway_1",
        name="spotlight_canvas_subgraph",
        arguments=json.dumps(
            {
                "node_ids": highlighted_nodes,
                "edge_ids": highlighted_edges,
                "path_order": path_order,
            }
        ),
    )
    synthesis_text = (
        "Highlighted the multi-hop evolutionary pathway on your Knowledge Graph canvas:\n"
        "- Attention Is All You Need -> GPT-2 -> LLaMA\n"
        "Unrelated paper nodes are dimmed to 15% opacity."
    )
    done_chunks = _make_responses_text_chunks(
        text=synthesis_text,
        reasoning="Spotlighting the evolutionary trajectory from Attention to autoregressive LLMs.",
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            _build_streaming_generator(call_chunks),
            _build_streaming_generator(done_chunks),
        ]
    )

    agent = GraphAgent(openai_client=mock_openai)
    events: list[dict[str, Any]] = []

    async for ev in agent.stream_chat(
        user_id=UUID("86e50ea5-fb9b-4aff-a1ae-319857e6c8a4"),
        message="Spotlight the multi-hop lineage path from Attention to LLaMA across our library on the canvas.",
        db=MagicMock(),
    ):
        events.append(ev)

    event_names = [e.get("event") for e in events]
    assert "tool_call" in event_names
    assert "graph_spotlight" in event_names, (
        f"Expected 'graph_spotlight' event in stream: {event_names}"
    )
    assert "observation" in event_names
    assert "delta" in event_names
    assert "done" in event_names

    # Verify graph_spotlight event data
    spotlight_ev = next(e for e in events if e.get("event") == "graph_spotlight")
    spotlight_data = spotlight_ev.get("data", {})

    assert spotlight_data.get("node_ids") == highlighted_nodes
    assert spotlight_data.get("edge_ids") == highlighted_edges
    assert spotlight_data.get("path_order") == path_order

    # Verify observation event confirms canvas spotlighting
    obs = next(e for e in events if e.get("event") == "observation")
    assert obs["data"]["name"] == "spotlight_canvas_subgraph"
    assert obs["data"]["result"]["status"] == "success"
    assert obs["data"]["result"]["node_ids"] == highlighted_nodes

    # Verify done event
    done_ev = next(e for e in events if e.get("event") == "done")
    assert done_ev["data"]["status"] == "completed"
