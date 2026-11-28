"""Tests for source_attributions persistence and Tiered Grounding (Phương án A) across GraphAgent and LatexCoauthorAgent."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from api.agents.graph_agent import DEFAULT_GRAPH_AGENT_SYSTEM, GraphAgent
from api.agents.latex_coauthor_agent import (
    DEFAULT_LATEX_COAUTHOR_SYSTEM,
    LatexCoauthorAgent,
)
from api.agents.sandbox_tools import (
    SandboxWorkspace,
    get_chat_completions_tool_definitions,
    get_responses_tool_definitions,
)
from api.db.models.draft_message import DraftMessageModel
from api.db.models.graph_message import GraphMessageModel
from api.schemas.draft import DraftMessageItem
from api.services.ai_tracing_service import AITracingService
from api.v1.endpoints.library import GraphMessageItem
from core.ports.scholarly_search import ScholarlyPaperSearchResult
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

REQUIRED_ATTRIBUTION_KEYS = {
    "id",
    "source_type",
    "title",
    "year",
    "document_id",
    "node_id",
    "arxiv_id",
    "snippet",
    "score",
    "bibtex_key",
    "bibtex_entry",
}


def _build_stream(chunks: list[SimpleNamespace]):
    async def _gen():
        for chunk in chunks:
            yield chunk

    return _gen()


def _make_tool_chunks(call_id: str, name: str, arguments: dict) -> list[SimpleNamespace]:
    item = SimpleNamespace(
        type="function_call",
        id=f"item_{call_id}",
        call_id=call_id,
        name=name,
        arguments=json.dumps(arguments),
    )
    return [
        SimpleNamespace(type="response.output_item.added", item=item),
        SimpleNamespace(type="response.output_item.done", item=item),
        SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(id=f"resp_{call_id}", usage={"total_tokens": 30}),
        ),
    ]


def _make_text_chunks(text: str, resp_id: str = "resp_text") -> list[SimpleNamespace]:
    return [
        SimpleNamespace(type="response.output_text.delta", delta=text),
        SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(id=resp_id, usage={"total_tokens": 40}),
        ),
    ]


def _assert_valid_attribution_shape(attr: dict) -> None:
    assert REQUIRED_ATTRIBUTION_KEYS.issubset(attr.keys())
    assert attr["source_type"] in {"library_graph", "library_pdf", "arxiv_live"}
    assert isinstance(attr["id"], str) and attr["id"]
    assert isinstance(attr["title"], str) and attr["title"]


@pytest.mark.asyncio
async def test_graph_agent_tiered_grounding_library_hit_skips_arxiv() -> None:
    """When personal knowledge graph returns a Paper hit + chunk, GraphAgent skips ArXiv and emits library attributions."""
    assert "search_knowledge_graph" in DEFAULT_GRAPH_AGENT_SYSTEM
    assert "No matching papers found in your personal library — searching ArXiv Live..." in (
        DEFAULT_GRAPH_AGENT_SYSTEM
    )

    doc_id = str(uuid4())
    node_id = str(uuid4())
    chunk_id = str(uuid4())

    mock_rag = MagicMock()
    mock_rag.query_graph = AsyncMock(
        return_value={
            "status": "success",
            "mode_used": "hybrid",
            "answer": "",
            "subgraph": {
                "nodes": [
                    {
                        "id": node_id,
                        "document_id": doc_id,
                        "paper_id": doc_id,
                        "type": "Paper",
                        "name": "FlashAttention: Fast and Memory-Efficient Exact Attention",
                        "metadata": {
                            "year": 2022,
                            "authors": ["Tri Dao", "Daniel Y. Fu"],
                            "document_id": doc_id,
                            "score": 0.94,
                        },
                    }
                ],
                "edges": [],
            },
            "evidence_chunks": [
                {
                    "chunk_id": chunk_id,
                    "document_id": doc_id,
                    "page_number": 3,
                    "chunk_text": "FlashAttention uses IO-aware tiling to avoid materializing the attention matrix.",
                    "score": 0.91,
                }
            ],
        }
    )

    mock_client = MagicMock()
    mock_client.responses = MagicMock()
    mock_client.responses.create = AsyncMock(
        side_effect=[
            _build_stream(
                _make_tool_chunks(
                    "call_kg_hit",
                    "search_knowledge_graph",
                    {"query": "FlashAttention IO-aware tiling", "mode": "hybrid"},
                )
            ),
            _build_stream(_make_text_chunks("FlashAttention uses IO-aware tiling [1].")),
        ]
    )

    agent = GraphAgent(graph_rag_service=mock_rag, openai_client=mock_client)
    with patch.object(
        agent,
        "search_academic_web_arxiv",
        side_effect=AssertionError("Must not call ArXiv when library graph returns hits"),
    ):
        events = [
            ev
            async for ev in agent.stream_chat(
                user_id=uuid4(),
                message="Explain FlashAttention tiling",
                db=MagicMock(),
            )
        ]

    done_ev = next(e for e in events if e.get("event") == "done")
    attributions = done_ev["data"].get("source_attributions")
    assert isinstance(attributions, list)
    assert len(attributions) >= 1
    for attr in attributions:
        _assert_valid_attribution_shape(attr)

    source_types = {a["source_type"] for a in attributions}
    assert "library_graph" in source_types or "library_pdf" in source_types
    assert "arxiv_live" not in source_types
    graph_item = next(a for a in attributions if a["source_type"] == "library_graph")
    assert graph_item["document_id"] == doc_id
    assert graph_item["node_id"] == node_id
    assert graph_item["year"] == 2022
    assert graph_item["bibtex_key"]
    assert graph_item["bibtex_entry"] and "@" in graph_item["bibtex_entry"]


@pytest.mark.asyncio
async def test_graph_agent_tiered_grounding_zero_hit_triggers_arxiv_live() -> None:
    """When personal graph returns 0 nodes and 0 chunks, GraphAgent falls back to search_academic_web_arxiv and emits arxiv_live."""
    mock_rag = MagicMock()
    mock_rag.query_graph = AsyncMock(
        return_value={
            "status": "success",
            "mode_used": "hybrid",
            "answer": "",
            "subgraph": {"nodes": [], "edges": []},
            "evidence_chunks": [],
        }
    )

    arxiv_paper = ScholarlyPaperSearchResult(
        title="Mamba: Linear-Time Sequence Modeling with Selective State Spaces",
        authors=["Albert Gu", "Tri Dao"],
        publication_year=2023,
        venue="arXiv",
        arxiv_id="2312.00752",
        abstract="We propose Mamba, a selective state space model achieving linear-time scaling.",
        access_status="open_access_pdf",
        pdf_url="https://arxiv.org/pdf/2312.00752.pdf",
    )

    mock_client = MagicMock()
    mock_client.responses = MagicMock()
    mock_client.responses.create = AsyncMock(
        side_effect=[
            _build_stream(
                _make_tool_chunks(
                    "call_kg_miss",
                    "search_knowledge_graph",
                    {"query": "Mamba selective state spaces", "mode": "hybrid"},
                )
            ),
            _build_stream(
                _make_tool_chunks(
                    "call_arxiv_fallback",
                    "search_academic_web_arxiv",
                    {"query": "Mamba selective state spaces"},
                )
            ),
            _build_stream(
                _make_text_chunks(
                    "No matching papers found in your personal library — searching ArXiv Live... "
                    "Mamba introduces selective state space layers."
                )
            ),
        ]
    )

    with patch(
        "api.adapters.scholarly_search_adapter.ScholarlySearchAdapter.search_papers",
        new=AsyncMock(return_value=[arxiv_paper]),
    ) as mock_search_papers:
        agent = GraphAgent(graph_rag_service=mock_rag, openai_client=mock_client)
        events = [
            ev
            async for ev in agent.stream_chat(
                user_id=uuid4(),
                message="What is Mamba selective state space modeling?",
                db=MagicMock(),
            )
        ]

    mock_search_papers.assert_awaited_once()
    done_ev = next(e for e in events if e.get("event") == "done")
    attributions = done_ev["data"].get("source_attributions")
    assert isinstance(attributions, list)
    assert len(attributions) == 1
    item = attributions[0]
    _assert_valid_attribution_shape(item)
    assert item["source_type"] == "arxiv_live"
    assert item["arxiv_id"] == "2312.00752"
    assert item["year"] == 2023
    assert item["bibtex_key"]
    assert item["bibtex_entry"] and "gu2023" in item["bibtex_key"]


@pytest.mark.asyncio
async def test_latex_coauthor_agent_tiered_grounding_and_search_arxiv_live(
    tmp_path: Path,
) -> None:
    """LatexCoauthorAgent uses library_pdf on library hit and search_arxiv_live (wrapped in tracer.tool) on 0-hit cold start."""
    assert "query_library_evidence" in DEFAULT_LATEX_COAUTHOR_SYSTEM
    assert "search_arxiv_live" in DEFAULT_LATEX_COAUTHOR_SYSTEM

    draft_id = uuid4()
    user_id = uuid4()
    doc_id = str(uuid4())

    # --- Test A: Library hit ---
    rag_hit = MagicMock()
    rag_hit.retrieve_writing_evidence = AsyncMock(
        return_value=[
            {
                "chunk_id": str(uuid4()),
                "document_id": doc_id,
                "document_title": "FlashAttention: Fast and Memory-Efficient Exact Attention",
                "authors": ["Tri Dao", "Daniel Y. Fu"],
                "year": 2022,
                "page_number": 3,
                "citation_key_hint": "dao2022flashattention",
                "bibtex_entry": "@article{dao2022flashattention, author={Tri Dao}, title={FlashAttention}, year={2022}}",
                "excerpt": "IO-aware tiling minimizes HBM reads and writes.",
                "score": 0.93,
            }
        ]
    )

    client_hit = MagicMock()
    client_hit.responses = MagicMock()
    client_hit.responses.create = AsyncMock(
        side_effect=[
            _build_stream(
                _make_tool_chunks(
                    "call_lib_hit",
                    "query_library_evidence",
                    {"query": "FlashAttention HBM"},
                )
            ),
            _build_stream(_make_text_chunks("Added citation \\cite{dao2022flashattention}.")),
        ]
    )

    agent_hit = LatexCoauthorAgent(graph_rag_service=rag_hit, openai_client=client_hit)
    events_hit = [
        ev
        async for ev in agent_hit.run_stream(
            draft_id=draft_id,
            user_id=user_id,
            message="Cite FlashAttention in intro",
            main_tex="\\documentclass{article}\\begin{document}Intro\\end{document}",
            db=AsyncMock(),
            workspace_dir=tmp_path / "hit_ws",
        )
    ]

    done_hit = next(e for e in events_hit if (e.get("event") or e.get("type")) == "done")
    attrs_hit = done_hit["data"].get("source_attributions")
    assert isinstance(attrs_hit, list)
    assert len(attrs_hit) == 1
    _assert_valid_attribution_shape(attrs_hit[0])
    assert attrs_hit[0]["source_type"] == "library_pdf"
    assert attrs_hit[0]["bibtex_key"] == "dao2022flashattention"
    assert attrs_hit[0]["document_id"] == doc_id

    # --- Test B: 0-hit cold start -> search_arxiv_live ---
    rag_miss = MagicMock()
    rag_miss.retrieve_writing_evidence = AsyncMock(return_value=[])

    arxiv_candidate = ScholarlyPaperSearchResult(
        title="Ring Attention with Blockwise Transformers for Near-Infinite Context",
        authors=["Hao Liu", "Matei Zaharia", "Pieter Abbeel"],
        publication_year=2023,
        venue="arXiv",
        arxiv_id="2310.01889",
        abstract="Blockwise computation of self-attention distributes long sequences across hosts.",
        access_status="open_access_pdf",
        pdf_url="https://arxiv.org/pdf/2310.01889.pdf",
    )

    client_miss = MagicMock()
    client_miss.responses = MagicMock()
    client_miss.responses.create = AsyncMock(
        side_effect=[
            _build_stream(
                _make_tool_chunks(
                    "call_lib_miss",
                    "query_library_evidence",
                    {"query": "Ring Attention"},
                )
            ),
            _build_stream(
                _make_tool_chunks(
                    "call_arxiv_live",
                    "search_arxiv_live",
                    {"query": "Ring Attention"},
                )
            ),
            _build_stream(
                _make_text_chunks(
                    "No matching papers found in your personal library — searching ArXiv Live... "
                    "Added \\cite{liu2023ring}."
                )
            ),
        ]
    )

    real_tracing = AITracingService(enabled=False)
    spy_tracing = MagicMock(wraps=real_tracing)
    agent_miss = LatexCoauthorAgent(
        graph_rag_service=rag_miss,
        openai_client=client_miss,
        ai_tracing=spy_tracing,
    )

    with patch(
        "api.adapters.scholarly_search_adapter.ScholarlySearchAdapter.search_papers",
        new=AsyncMock(return_value=[arxiv_candidate]),
    ) as mock_search_papers:
        events_miss = [
            ev
            async for ev in agent_miss.run_stream(
                draft_id=draft_id,
                user_id=user_id,
                message="Cite Ring Attention",
                main_tex="\\documentclass{article}\\begin{document}Intro\\end{document}",
                db=AsyncMock(),
                workspace_dir=tmp_path / "miss_ws",
            )
        ]

    mock_search_papers.assert_awaited_once()
    spy_tracing.tool.assert_called()
    tool_span_names = [
        call.kwargs.get("name") or (call.args[0] if call.args else "")
        for call in spy_tracing.tool.call_args_list
    ]
    assert "tool.search_arxiv_live" in tool_span_names

    arxiv_obs = next(
        e
        for e in events_miss
        if (e.get("event") or e.get("type")) == "observation"
        and e.get("data", {}).get("name") == "search_arxiv_live"
    )
    obs_paper = arxiv_obs["data"]["result"]["papers"][0]
    assert obs_paper["bibtex_key"]
    assert obs_paper["bibtex_entry"] and obs_paper["bibtex_key"] in obs_paper["bibtex_entry"]

    done_miss = next(e for e in events_miss if (e.get("event") or e.get("type")) == "done")
    attrs_miss = done_miss["data"].get("source_attributions")
    assert isinstance(attrs_miss, list)
    assert len(attrs_miss) == 1
    _assert_valid_attribution_shape(attrs_miss[0])
    assert attrs_miss[0]["source_type"] == "arxiv_live"
    assert attrs_miss[0]["arxiv_id"] == "2310.01889"
    assert attrs_miss[0]["bibtex_key"] == obs_paper["bibtex_key"]


def test_sandbox_tool_definitions_include_search_arxiv_live_flat_schema(tmp_path: Path) -> None:
    """get_responses_tool_definitions includes search_arxiv_live with flat Responses API schema."""
    flat_tools = get_responses_tool_definitions()
    by_name = {t["name"]: t for t in flat_tools}
    assert "search_arxiv_live" in by_name
    tool_def = by_name["search_arxiv_live"]
    assert tool_def["type"] == "function"
    assert tool_def["name"] == "search_arxiv_live"
    assert "function" not in tool_def
    assert tool_def["parameters"]["type"] == "object"
    assert "query" in tool_def["parameters"]["properties"]
    assert "query" in tool_def["parameters"]["required"]

    nested_tools = get_chat_completions_tool_definitions()
    nested_by_name = {t["function"]["name"]: t for t in nested_tools}
    assert "search_arxiv_live" in nested_by_name
    assert SandboxWorkspace.get_responses_tool_definitions() == flat_tools


def test_graph_and_draft_message_models_accept_source_attributions() -> None:
    """GraphMessageModel, DraftMessageModel, GraphMessageItem, and DraftMessageItem support source_attributions."""
    sample_attrs = [
        {
            "id": "graph:node-1",
            "source_type": "library_graph",
            "title": "Attention Is All You Need",
            "year": 2017,
            "document_id": str(uuid4()),
            "node_id": str(uuid4()),
            "arxiv_id": "1706.03762",
            "snippet": "Self-attention replaces recurrence.",
            "score": 0.96,
            "bibtex_key": "vaswani2017attention",
            "bibtex_entry": "@article{vaswani2017attention, author={Ashish Vaswani}, title={Attention Is All You Need}, year={2017}}",
        }
    ]
    now = datetime.now(UTC)
    g_msg = GraphMessageModel(
        id=uuid4(),
        user_id=uuid4(),
        role="assistant",
        content="Synthesis",
        source_attributions=sample_attrs,
        created_at=now,
    )
    assert g_msg.source_attributions == sample_attrs
    g_item = GraphMessageItem.model_validate(g_msg)
    assert g_item.source_attributions == sample_attrs

    d_msg = DraftMessageModel(
        id=uuid4(),
        user_id=uuid4(),
        draft_id=uuid4(),
        role="assistant",
        content="Draft update",
        source_attributions=sample_attrs,
        created_at=now,
    )
    assert d_msg.source_attributions == sample_attrs
    d_item = DraftMessageItem.model_validate(d_msg)
    assert d_item.source_attributions == sample_attrs

    # Legacy None parity
    g_legacy = GraphMessageModel(
        id=uuid4(), user_id=uuid4(), role="assistant", content="Legacy", created_at=now
    )
    d_legacy = DraftMessageModel(
        id=uuid4(),
        user_id=uuid4(),
        draft_id=uuid4(),
        role="assistant",
        content="Legacy",
        created_at=now,
    )
    assert GraphMessageItem.model_validate(g_legacy).source_attributions is None
    assert DraftMessageItem.model_validate(d_legacy).source_attributions is None


@pytest.mark.asyncio
async def test_mock_mode_emits_deterministic_source_attributions_without_network(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """LocalMockOpenAIClient emits deterministic source_attributions in GraphAgent and LatexCoauthorAgent without network calls."""
    from api.adapters.mock_llm import LocalMockOpenAIClient
    from api.core import config

    monkeypatch.setattr(config.settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(config.settings, "LLM_PROVIDER", "mock")
    monkeypatch.setattr(config.settings, "OPENAI_API_KEY", None)

    with patch(
        "api.adapters.scholarly_search_adapter.ScholarlySearchAdapter.search_papers",
        side_effect=AssertionError("Mock mode must not hit external scholarly search"),
    ):
        graph_agent = GraphAgent(openai_client=LocalMockOpenAIClient())
        graph_events = [
            ev
            async for ev in graph_agent.stream_chat(
                user_id=uuid4(),
                message="Explain attention graph",
            )
        ]
        graph_done = next(e for e in graph_events if e.get("event") == "done")
        graph_attrs = graph_done["data"].get("source_attributions")
        assert isinstance(graph_attrs, list) and len(graph_attrs) >= 1
        _assert_valid_attribution_shape(graph_attrs[0])
        assert graph_attrs[0]["source_type"] == "library_graph"

        coauthor_agent = LatexCoauthorAgent(openai_client=LocalMockOpenAIClient())
        coauthor_events = [
            ev
            async for ev in coauthor_agent.run_stream(
                draft_id=uuid4(),
                user_id=uuid4(),
                message="Add benchmark table",
                main_tex="\\documentclass{article}\\begin{document}Hello\\end{document}",
                workspace_dir=tmp_path,
            )
        ]
        coauthor_done = next(
            e for e in coauthor_events if (e.get("event") or e.get("type")) == "done"
        )
        coauthor_attrs = coauthor_done["data"].get("source_attributions")
        assert isinstance(coauthor_attrs, list) and len(coauthor_attrs) >= 1
        _assert_valid_attribution_shape(coauthor_attrs[0])
        assert coauthor_attrs[0]["source_type"] == "library_pdf"


@pytest.mark.asyncio
async def test_endpoints_and_services_persist_source_attributions(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    tmp_path: Path,
) -> None:
    """stream_graph_chat and DraftService.stream_chat_assist persist source_attributions onto DB messages."""
    sample_graph_attrs = [
        {
            "id": "graph:p1",
            "source_type": "library_graph",
            "title": "GraphRAG Paper",
            "year": 2024,
            "document_id": str(uuid4()),
            "node_id": "p1",
            "arxiv_id": None,
            "snippet": "Community summaries enable global sensemaking.",
            "score": 0.92,
            "bibtex_key": "edge2024graphrag",
            "bibtex_entry": "@article{edge2024graphrag, author={Darren Edge}, title={GraphRAG Paper}, year={2024}}",
        }
    ]

    async def _mock_graph_stream(*args, **kwargs):
        yield {"event": "delta", "data": {"content": "Graph insight."}}
        yield {
            "event": "done",
            "data": {
                "answer": "Graph insight.",
                "source_attributions": sample_graph_attrs,
                "status": "completed",
            },
        }

    with patch("api.agents.graph_agent.GraphAgent.stream_chat", side_effect=_mock_graph_stream):
        async with async_client.stream(
            "POST",
            "/api/v1/library/graph/chat:stream",
            headers=auth_headers,
            json={"message": "Explain GraphRAG"},
        ) as resp:
            assert resp.status_code == 200
            raw = ""
            async for chunk in resp.aiter_text():
                raw += chunk

    thread_id = None
    for block in raw.strip().split("\n\n"):
        if "event: thread" in block:
            data_line = next(ln for ln in block.splitlines() if ln.startswith("data:"))
            thread_id = json.loads(data_line.replace("data:", "", 1).strip())["thread_id"]
    assert thread_id is not None

    msgs_resp = await async_client.get(
        f"/api/v1/library/graph/threads/{thread_id}/messages",
        headers=auth_headers,
    )
    assert msgs_resp.status_code == 200
    msgs = msgs_resp.json()["data"]
    assert msgs[1]["source_attributions"] == sample_graph_attrs

    # Writing draft persistence via DraftService.stream_chat_assist
    sample_writing_attrs = [
        {
            "id": "arxiv:2310.01889",
            "source_type": "arxiv_live",
            "title": "Ring Attention",
            "year": 2023,
            "document_id": None,
            "node_id": None,
            "arxiv_id": "2310.01889",
            "snippet": "Blockwise transformers.",
            "score": None,
            "bibtex_key": "liu2023ring",
            "bibtex_entry": "@article{liu2023ring, author={Hao Liu}, title={Ring Attention}, year={2023}}",
        }
    ]
    draft_resp = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Attribution Test Draft", "content": "\\section{Intro}"},
    )
    assert draft_resp.status_code == 201
    draft_id = draft_resp.json()["data"]["id"]

    async def _mock_writing_stream(*args, **kwargs):
        yield {"event": "delta", "data": {"content": "Cited Ring Attention."}}
        yield {
            "event": "done",
            "data": {
                "final_answer": "Cited Ring Attention.",
                "main_tex": "\\section{Intro}",
                "bib_content": "",
                "source_attributions": sample_writing_attrs,
                "status": "completed",
            },
        }

    with patch.object(LatexCoauthorAgent, "run_stream", side_effect=_mock_writing_stream):
        async with async_client.stream(
            "POST",
            f"/api/v1/drafts/{draft_id}/chat:stream",
            headers=auth_headers,
            json={"prompt": "Cite Ring Attention"},
        ) as w_resp:
            assert w_resp.status_code == 200
            w_raw = ""
            async for chunk in w_resp.aiter_text():
                w_raw += chunk

    w_thread_id = None
    w_done_data = None
    for block in w_raw.strip().split("\n\n"):
        lines = block.splitlines()
        ev_line = next((ln for ln in lines if ln.startswith("event:")), "")
        data_line = next((ln for ln in lines if ln.startswith("data:")), "")
        if not data_line:
            continue
        payload = json.loads(data_line.replace("data:", "", 1).strip())
        if "thread" in ev_line:
            w_thread_id = payload["thread_id"]
        if "done" in ev_line:
            w_done_data = payload

    assert w_thread_id is not None
    assert w_done_data is not None
    assert w_done_data.get("source_attributions") == sample_writing_attrs

    w_msgs_resp = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads/{w_thread_id}/messages",
        headers=auth_headers,
    )
    assert w_msgs_resp.status_code == 200
    w_msgs = w_msgs_resp.json()["data"]
    assert w_msgs[1]["source_attributions"] == sample_writing_attrs


@pytest.mark.asyncio
async def test_graph_sse_done_empty_attributions_does_not_suppress_extracted_attributions(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """When agent emits done with source_attributions=[], SSE done must still receive extracted tool attributions."""
    doc_id = str(uuid4())
    node_id = str(uuid4())

    async def _mock_stream_with_empty_done_attrs(*args, **kwargs):
        yield {
            "event": "observation",
            "data": {
                "name": "search_knowledge_graph",
                "result": {
                    "subgraph": {
                        "nodes": [
                            {
                                "id": node_id,
                                "document_id": doc_id,
                                "paper_id": doc_id,
                                "type": "Paper",
                                "name": "FlashAttention",
                                "metadata": {
                                    "year": 2022,
                                    "authors": ["Tri Dao"],
                                    "document_id": doc_id,
                                    "score": 0.91,
                                },
                            }
                        ],
                        "edges": [],
                    },
                    "evidence_chunks": [],
                },
            },
        }
        yield {"event": "delta", "data": {"content": "FlashAttention answer."}}
        yield {
            "event": "done",
            "data": {
                "answer": "FlashAttention answer.",
                "source_attributions": [],
                "status": "completed",
            },
        }

    with patch(
        "api.agents.graph_agent.GraphAgent.stream_chat",
        side_effect=_mock_stream_with_empty_done_attrs,
    ):
        async with async_client.stream(
            "POST",
            "/api/v1/library/graph/chat:stream",
            headers=auth_headers,
            json={"message": "Explain FlashAttention"},
        ) as resp:
            assert resp.status_code == 200
            raw = ""
            async for chunk in resp.aiter_text():
                raw += chunk

    done_payload = None
    for block in raw.strip().split("\n\n"):
        lines = block.splitlines()
        ev_line = next((ln for ln in lines if ln.startswith("event:")), "")
        data_line = next((ln for ln in lines if ln.startswith("data:")), "")
        if "done" in ev_line and data_line:
            done_payload = json.loads(data_line.replace("data:", "", 1).strip())

    assert done_payload is not None
    attrs = done_payload.get("source_attributions")
    assert isinstance(attrs, list) and len(attrs) == 1
    assert attrs[0]["source_type"] == "library_graph"
    assert attrs[0]["document_id"] == doc_id


@pytest.mark.asyncio
async def test_open_reading_persists_to_library_with_folder_and_invalidates_graph_cache(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /discovery/open-reading with is_persistent=True and folder_id persists document, validates folder, and invalidates graph cache."""
    from uuid import UUID

    from api.db.models.document import DocumentModel
    from sqlalchemy import select

    folder_resp = await async_client.post(
        "/api/v1/folders",
        headers=auth_headers,
        json={"name": "Saved ArXiv Folder", "color": "#0ea5e9"},
    )
    assert folder_resp.status_code == 201
    folder_id = folder_resp.json()["data"]["id"]

    # 1. Missing / unauthorized folder_id returns 404
    bad_resp = await async_client.post(
        "/api/v1/discovery/open-reading",
        headers=auth_headers,
        json={
            "title": "Nonexistent Folder Paper",
            "arxiv_id": "2401.99999",
            "folder_id": str(uuid4()),
            "is_persistent": True,
        },
    )
    assert bad_resp.status_code == 404

    # 2. Valid folder_id + is_persistent=True persists document & invalidates graph cache
    import hashlib

    import fitz
    from api.deps import get_storage

    pdf_doc = fitz.open()
    for page_idx in range(2):
        page = pdf_doc.new_page()
        page.insert_text(
            (72, 72),
            f"FlashAttention-3 Page {page_idx + 1}: " + ("Asynchronous Hopper GPU attention " * 35),
        )
    valid_pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()
    valid_hash = hashlib.sha256(valid_pdf_bytes).hexdigest()
    storage = get_storage()

    async def _bytes_stream():
        yield valid_pdf_bytes

    await storage.save_blob(_bytes_stream(), valid_hash)

    with (
        patch(
            "api.services.document_service.DocumentService.ingest_pdf_from_url",
            new_callable=AsyncMock,
            return_value=(valid_hash, len(valid_pdf_bytes)),
        ),
        patch(
            "api.v1.endpoints.discovery.invalidate_user_graph_cache",
            new_callable=AsyncMock,
        ) as mock_invalidate,
    ):
        save_resp = await async_client.post(
            "/api/v1/discovery/open-reading",
            headers=auth_headers,
            json={
                "title": "FlashAttention-3: Fast and Accurate Attention",
                "authors": ["Jay Shah", "Tri Dao"],
                "publication_year": 2024,
                "arxiv_id": "2407.08608",
                "pdf_url": "https://arxiv.org/pdf/2407.08608.pdf",
                "abstract": "Asynchronous attention on Hopper GPUs.",
                "folder_id": folder_id,
                "is_persistent": True,
            },
        )
        assert save_resp.status_code == 201
        doc_id = save_resp.json()["data"]["document_id"]
        mock_invalidate.assert_awaited_once()

    doc_row = (
        await db_session.execute(select(DocumentModel).where(DocumentModel.id == UUID(doc_id)))
    ).scalar_one()
    assert doc_row.is_persistent is True
    assert doc_row.is_starred is True
    assert doc_row.starred_at is not None
    assert doc_row.folder_id == UUID(folder_id)

    list_resp = await async_client.get(
        f"/api/v1/documents?star=true&folder_id={folder_id}",
        headers=auth_headers,
    )
    assert list_resp.status_code == 200
    items = list_resp.json()["data"]
    assert any(item["id"] == doc_id for item in items)

    # 3. Default is_persistent=False remains non-persistent and skips graph cache invalidation
    with patch(
        "api.v1.endpoints.discovery.invalidate_user_graph_cache",
        new_callable=AsyncMock,
    ) as mock_invalidate_ephemeral:
        ephemeral_resp = await async_client.post(
            "/api/v1/discovery/open-reading",
            headers=auth_headers,
            json={"title": "Ephemeral Discovery Paper", "arxiv_id": "2401.00001"},
        )
        assert ephemeral_resp.status_code == 201
        ephemeral_id = ephemeral_resp.json()["data"]["document_id"]
        mock_invalidate_ephemeral.assert_not_awaited()

    ephemeral_row = (
        await db_session.execute(
            select(DocumentModel).where(DocumentModel.id == UUID(ephemeral_id))
        )
    ).scalar_one()
    assert ephemeral_row.is_persistent is False
    assert ephemeral_row.is_starred is False
    assert ephemeral_row.folder_id is None
