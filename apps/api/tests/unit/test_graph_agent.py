"""Unit tests for GraphAgent and POST /api/v1/library/graph/chat:stream."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from api import app
from api.agents.graph_agent import GraphAgent
from api.db.models.user import UserModel
from api.db.session import get_db
from api.deps import get_current_user
from api.services.skill_manager import SkillManagerService, get_skill_manager
from httpx import ASGITransport, AsyncClient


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
            response=MagicMock(usage={"total_tokens": 40}, id="resp_done"),
        )
    )
    return chunks


def test_graph_agent_initialization():
    """Verify GraphAgent initializes with custom parameters and proper defaults."""
    mock_graph_rag = MagicMock()
    mock_openai = MagicMock()
    custom_skills = SkillManagerService()

    agent = GraphAgent(
        graph_rag_service=mock_graph_rag,
        openai_client=mock_openai,
        skill_manager=custom_skills,
        model="gpt-4o",
        reasoning_effort="high",
        max_react_turns=4,
    )

    assert agent.graph_rag_service is mock_graph_rag
    assert agent.openai_client is mock_openai
    assert agent.skill_manager is custom_skills
    assert agent.model == "gpt-4o"
    assert agent.reasoning_effort == "high"
    assert agent.max_react_turns == 4

    # Default initialization
    default_agent = GraphAgent()
    assert default_agent.model == "gpt-6-luna"
    assert default_agent.reasoning_effort is None
    assert default_agent.max_react_turns == 6
    assert default_agent.skill_manager is get_skill_manager()


def test_graph_agent_instructions_include_literature_synthesis():
    """Verify build_system_instructions injects literature_synthesis skill from SkillManager."""
    agent = GraphAgent()
    instructions = agent.build_system_instructions()

    assert "## ACTIVE SPECIALIZED SKILLS & CONSTRAINTS" in instructions
    assert "literature_synthesis" in instructions
    assert "Evolutionary Trajectory" in instructions or "Literature Synthesis" in instructions


@pytest.mark.asyncio
async def test_graph_agent_search_knowledge_graph_tool():
    """Verify calling search_knowledge_graph tool yields tool_call and observation events."""
    mock_graph_rag = MagicMock()
    mock_graph_rag.query_graph = AsyncMock(
        return_value={
            "status": "success",
            "subgraph": {
                "nodes": [{"id": "node_vaswani_2017", "label": "Attention Is All You Need"}],
                "edges": [],
            },
            "answer": "Transformer replaces recurrence with self-attention.",
        }
    )

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    call_chunks = _make_responses_function_call_chunks(
        call_id="call_kg_1",
        name="search_knowledge_graph",
        arguments='{"query": "Transformer attention", "mode": "hybrid"}',
    )
    done_chunks = _make_responses_text_chunks(
        text="The knowledge graph contains the seminal 2017 Transformer paper.",
        reasoning="I will query the scholar graph for attention mechanism.",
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
        user_id=uuid4(),
        message="Explain Transformer attention in the graph",
        db=MagicMock(),
    ):
        events.append(ev)

    event_names = [e.get("event") for e in events]
    assert "reasoning" in event_names
    assert "tool_call" in event_names
    assert "observation" in event_names
    assert "delta" in event_names
    assert "done" in event_names

    tc_ev = next(e for e in events if e.get("event") == "tool_call")
    assert tc_ev["data"]["name"] == "search_knowledge_graph"
    assert tc_ev["data"]["arguments"]["query"] == "Transformer attention"

    obs_ev = next(e for e in events if e.get("event") == "observation")
    assert obs_ev["data"]["name"] == "search_knowledge_graph"
    assert "node_vaswani_2017" in str(obs_ev["data"]["result"])


@pytest.mark.asyncio
async def test_graph_agent_spotlight_canvas_subgraph_tool():
    """Verify calling spotlight_canvas_subgraph tool yields graph_spotlight SSE event."""
    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    call_chunks = _make_responses_function_call_chunks(
        call_id="call_spotlight_1",
        name="spotlight_canvas_subgraph",
        arguments=json.dumps(
            {
                "node_ids": ["node_bahdanau_2014", "node_vaswani_2017"],
                "edge_ids": ["edge_evolves_into"],
                "path_order": ["node_bahdanau_2014", "node_vaswani_2017"],
            }
        ),
    )
    done_chunks = _make_responses_text_chunks(
        text="Highlighted evolutionary sequence from Bahdanau to Vaswani on canvas."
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
        user_id=uuid4(),
        message="Trace evolution from Bahdanau attention to Transformer",
    ):
        events.append(ev)

    event_names = [e.get("event") for e in events]
    assert "graph_spotlight" in event_names

    spotlight_ev = next(e for e in events if e.get("event") == "graph_spotlight")
    assert spotlight_ev["data"]["node_ids"] == ["node_bahdanau_2014", "node_vaswani_2017"]
    assert spotlight_ev["data"]["edge_ids"] == ["edge_evolves_into"]
    assert spotlight_ev["data"]["path_order"] == ["node_bahdanau_2014", "node_vaswani_2017"]

    done_ev = next(e for e in events if e.get("event") == "done")
    assert done_ev["data"]["status"] == "completed"


@pytest.mark.asyncio
async def test_graph_agent_search_academic_web_arxiv_tool():
    """Verify calling search_academic_web_arxiv tool returns paper candidates for library import."""
    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    call_chunks = _make_responses_function_call_chunks(
        call_id="call_arxiv_1",
        name="search_academic_web_arxiv",
        arguments='{"query": "Bahdanau Neural Machine Translation by Jointly Learning to Align and Translate"}',
    )
    done_chunks = _make_responses_text_chunks(
        text="Found the seminal Bahdanau et al. paper on ArXiv."
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            _build_streaming_generator(call_chunks),
            _build_streaming_generator(done_chunks),
        ]
    )

    agent = GraphAgent(openai_client=mock_openai)

    # Mock tool direct execution
    with patch.object(agent, "search_academic_web_arxiv") as mock_search:
        mock_search.return_value = {
            "status": "success",
            "query": "Bahdanau",
            "papers": [
                {
                    "title": "Neural Machine Translation by Jointly Learning to Align and Translate",
                    "arxiv_id": "1409.0473",
                    "authors": ["Dzmitry Bahdanau", "Kyunghyun Cho", "Yoshua Bengio"],
                    "publication_year": 2014,
                    "pdf_url": "https://arxiv.org/pdf/1409.0473.pdf",
                }
            ],
        }

        events: list[dict[str, Any]] = []
        async for ev in agent.stream_chat(
            user_id=uuid4(),
            message="Search for Bahdanau paper on ArXiv",
        ):
            events.append(ev)

        obs_ev = next(e for e in events if e.get("event") == "observation")
        assert obs_ev["data"]["name"] == "search_academic_web_arxiv"
        assert obs_ev["data"]["result"]["papers"][0]["arxiv_id"] == "1409.0473"


@pytest.mark.asyncio
async def test_graph_chat_stream_endpoint():
    """Verify POST /api/v1/library/graph/chat:stream returns 200 StreamingResponse with SSE chunks."""
    user_id = uuid4()
    mock_user = UserModel(
        id=user_id,
        email="scholar@verischolar.org",
        full_name="Scholar Researcher",
        role="researcher",
        is_active=True,
    )

    async def fake_stream_chat(*args, **kwargs):
        yield {"event": "reasoning", "data": {"content": "Inspecting personal knowledge graph..."}}
        yield {
            "event": "graph_spotlight",
            "data": {
                "node_ids": ["node_1"],
                "edge_ids": [],
                "path_order": ["node_1"],
            },
        }
        yield {"event": "delta", "data": {"content": "Found 1 seminal paper node."}}
        yield {
            "event": "done",
            "data": {"answer": "Found 1 seminal paper node.", "status": "completed"},
        }

    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: AsyncMock()

    try:
        with patch("api.agents.graph_agent.GraphAgent.stream_chat", side_effect=fake_stream_chat):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                resp = await ac.post(
                    "/api/v1/library/graph/chat:stream",
                    json={
                        "message": "Spotlight seminal papers on attention",
                        "folder_id": None,
                        "model": "gpt-4o",
                        "reasoning_effort": "low",
                        "history": [],
                    },
                )

                assert resp.status_code == 200
                assert resp.headers["content-type"].startswith("text/event-stream")
                body = resp.text

                assert "event: reasoning" in body
                assert "event: graph_spotlight" in body
                assert "node_1" in body
                assert "event: delta" in body
                assert "event: done" in body
                assert "completed" in body
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_db, None)


def test_graph_agent_tool_definitions():
    """Verify tool definitions contain all 3 required tools with proper Responses API and Chat Completions schema."""
    agent = GraphAgent()

    # Flat schema for OpenAI Responses API
    responses_tools = agent.get_openai_tool_definitions(flat=True)
    tool_names = [t["name"] for t in responses_tools]
    assert "search_knowledge_graph" in tool_names
    assert "spotlight_canvas_subgraph" in tool_names
    assert "search_academic_web_arxiv" in tool_names
    assert "open_wiki_section" not in tool_names

    spotlight_def = next(t for t in responses_tools if t["name"] == "spotlight_canvas_subgraph")
    props = spotlight_def["parameters"]["properties"]
    assert "node_ids" in props
    assert "edge_ids" in props
    assert "path_order" in props
    assert "node_ids" in spotlight_def["parameters"]["required"]

    # Nested schema for OpenAI Chat Completions fallback
    chat_tools = agent.get_chat_completions_tool_definitions()
    chat_tool_names = [t["function"]["name"] for t in chat_tools]
    assert set(chat_tool_names) == set(tool_names)


@pytest.mark.asyncio
async def test_graph_agent_direct_methods():
    """Verify direct tool methods on GraphAgent execute successfully."""
    agent = GraphAgent()

    # spotlight_canvas_subgraph
    spot_res = await agent.spotlight_canvas_subgraph(
        node_ids=["n1", "n2"], edge_ids=["e1"], path_order=["n1", "n2"]
    )
    assert spot_res["status"] == "success"
    assert spot_res["node_ids"] == ["n1", "n2"]
    assert spot_res["edge_ids"] == ["e1"]
    assert spot_res["path_order"] == ["n1", "n2"]

    # search_knowledge_graph without db
    kg_res = await agent.search_knowledge_graph(query="Transformer")
    assert kg_res["status"] == "success"
    assert kg_res["query"] == "Transformer"


@pytest.mark.asyncio
async def test_graph_agent_chat_completions_fallback():
    """Verify fallback to chat.completions API when responses API is unavailable."""
    mock_client = MagicMock()
    # Explicitly set responses to None to simulate pre-Responses client
    mock_client.responses = None

    tool_call_mock = MagicMock()
    tool_call_mock.id = "call_fb_1"
    tool_call_mock.function.name = "spotlight_canvas_subgraph"
    tool_call_mock.function.arguments = json.dumps({"node_ids": ["n10"]})

    turn1_choice = MagicMock()
    turn1_choice.delta.tool_calls = [tool_call_mock]
    turn1_choice.delta.content = None
    turn1_choice.delta.reasoning_content = "Spotlighting fallback node"

    turn2_choice = MagicMock()
    turn2_choice.delta.tool_calls = None
    turn2_choice.delta.content = "Done spotlighting on fallback."
    turn2_choice.delta.reasoning_content = None

    chunk1 = MagicMock(choices=[turn1_choice])
    chunk2 = MagicMock(choices=[turn2_choice])

    mock_client.chat.completions.create = MagicMock(
        side_effect=[
            _build_streaming_generator([chunk1]),
            _build_streaming_generator([chunk2]),
        ]
    )

    agent = GraphAgent(openai_client=mock_client)
    events: list[dict[str, Any]] = []

    async for ev in agent.stream_chat(
        user_id=uuid4(),
        message="Spotlight node 10",
        conversation_history=[{"role": "user", "content": "Prior message"}],
    ):
        events.append(ev)

    event_names = [e.get("event") for e in events]
    assert "reasoning" in event_names
    assert "tool_call" in event_names
    assert "graph_spotlight" in event_names
    assert "delta" in event_names
    assert "done" in event_names


@pytest.mark.asyncio
async def test_graph_agent_folder_scope_omits_arxiv_tools_and_blocks_external_search():
    """Strict folder_id scope omits ArXiv external tools and blocks direct external search calls."""
    mock_graph_rag = MagicMock()
    mock_graph_rag.query_graph = AsyncMock(
        return_value={
            "status": "success",
            "subgraph": {"nodes": [], "edges": []},
            "evidence_chunks": [],
        }
    )
    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()
    captured_tool_names: list[list[str]] = []

    async def _create(**kwargs: Any) -> Any:
        captured_tool_names.append([t["name"] for t in kwargs.get("tools", [])])
        return _build_streaming_generator(
            _make_responses_text_chunks(text="No matching paper was found in the selected folder.")
        )

    mock_openai.responses.create = AsyncMock(side_effect=_create)
    agent = GraphAgent(graph_rag_service=mock_graph_rag, openai_client=mock_openai)
    scoped_folder = uuid4()

    events = [
        ev
        async for ev in agent.stream_chat(
            user_id=uuid4(),
            folder_id=scoped_folder,
            message="What is SA-1B mask count?",
            db=MagicMock(),
        )
    ]
    assert captured_tool_names
    assert "search_knowledge_graph" in captured_tool_names[0]
    assert "search_academic_web_arxiv" not in captured_tool_names[0]
    assert "search_arxiv" not in captured_tool_names[0]
    assert any(ev.get("event") == "done" for ev in events)

    # Belt-and-suspenders: direct _execute_tool blocks ArXiv search when folder_id is set
    blocked = await agent._execute_tool(
        name="search_academic_web_arxiv",
        args={"query": "Segment Anything"},
        user_id=uuid4(),
        folder_id=scoped_folder,
        db=MagicMock(),
    )
    assert blocked["status"] == "error"


def test_graph_agent_normalizes_evidence_document_title_and_edge_names():
    """_normalize_graph_search_result enriches evidence document_title and readable edge names."""
    p_id = str(uuid4())
    m_id = str(uuid4())
    d_id = str(uuid4())
    raw = {
        "status": "success",
        "subgraph": {
            "nodes": [
                {"id": p_id, "document_id": d_id, "type": "Paper", "name": "DistServe"},
                {"id": m_id, "document_id": d_id, "type": "MetricResult", "name": "7.4x requests"},
            ],
            "edges": [
                {"id": "e1", "source": p_id, "target": m_id, "type": "ACHIEVES"},
            ],
        },
        "evidence_chunks": [
            {
                "chunk_id": "c1",
                "document_id": d_id,
                "page_number": 1,
                "chunk_text": "DistServe achieves 7.4x.",
            },
        ],
    }
    norm = GraphAgent._normalize_graph_search_result(raw, query="DistServe 7.4x", mode="hybrid")
    assert norm["evidence_chunks"][0]["document_title"] == "DistServe"
    assert norm["edges"][0]["source_name"] == "DistServe"
    assert norm["edges"][0]["target_name"] == "7.4x requests"


def test_graph_rag_decimal_token_extraction_and_description_preservation() -> None:
    from api.services.graph_rag_service import _extract_query_content_tokens

    tokens_colbert = _extract_query_content_tokens(
        "Which retrieval paper achieves 40.8% MRR@10 on MS MARCO 50k with 6-10x footprint reduction?"
    )
    assert "40.8" in tokens_colbert
    assert "6–10" in tokens_colbert or "6-10" in tokens_colbert

    tokens_dist = _extract_query_content_tokens("7.4x more requests under latency constraints")
    assert "7.4" in tokens_dist

    p_id = str(uuid4())
    raw = {
        "status": "success",
        "subgraph": {
            "nodes": [
                {
                    "id": p_id,
                    "type": "Concept",
                    "name": "Residual compression",
                    "description": "Reduces footprint by 6-10x via centroid residuals.",
                }
            ],
            "edges": [],
        },
        "evidence_chunks": [],
    }
    norm = GraphAgent._normalize_graph_search_result(
        raw, query="Residual compression", mode="hybrid"
    )
    assert norm["nodes"][0]["description"] == "Reduces footprint by 6-10x via centroid residuals."
