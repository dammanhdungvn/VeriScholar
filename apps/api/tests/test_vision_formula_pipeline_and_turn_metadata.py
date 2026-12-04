"""Tests for 2-step formula search pipeline on /graph and vision/quotes/follow-ups across all 3 agents."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
from api.adapters.mock_llm import LocalMockOpenAIClient
from api.agents.graph_agent import (
    CHAT_COMPLETIONS_GRAPH_TOOLS,
    DEFAULT_GRAPH_AGENT_SYSTEM,
    GraphAgent,
)
from api.agents.latex_coauthor_agent import LatexCoauthorAgent
from api.agents.socratic_agent import SocraticAgent
from api.core import config
from api.db.models import (
    ChatAttachmentModel,
    DocumentChunkModel,
    DocumentModel,
    FolderModel,
    GraphEdgeModel,
    GraphNodeModel,
    ResearchSessionModel,
    SessionDocumentModel,
    UserModel,
)
from api.schemas.draft import DraftChatStreamRequest, DraftMessageItem
from api.schemas.session import SessionChatMessageRequest, SessionTurnItem
from api.services.ai_tracing_service import AITracingService
from api.services.graph_rag_service import GraphRAGService
from api.v1.endpoints.library import GraphChatStreamRequest, GraphMessageItem
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde"
)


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


def _parse_sse_events(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in raw_text.strip().split("\n\n"):
        lines = block.splitlines()
        ev_line = next((ln for ln in lines if ln.startswith("event:")), "")
        data_line = next((ln for ln in lines if ln.startswith("data:")), "")
        if not data_line:
            continue
        raw_json = data_line.replace("data:", "", 1).strip()
        if raw_json == "[DONE]":
            continue
        ev_name = ev_line.replace("event:", "", 1).strip() if ev_line else "message"
        events.append((ev_name, json.loads(raw_json)))
    return events


@pytest.mark.asyncio
async def test_graph_rag_search_formulas_2_step_lookup_and_scope(
    db_session: AsyncSession,
) -> None:
    """GraphRAGService.search_formulas extracts tokens, matches Formula/Paper/chunks, and respects folder & persistent scope."""
    user = UserModel(
        id=uuid4(),
        email=f"formula.{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="Formula Tester",
        hashed_password="x",
    )
    folder_in = FolderModel(id=uuid4(), user_id=user.id, name="Transformers")
    folder_out = FolderModel(id=uuid4(), user_id=user.id, name="Other Folder")
    db_session.add_all([user, folder_in, folder_out])
    await db_session.flush()

    doc_in = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        folder_id=folder_in.id,
        filename="vaswani2017.pdf",
        title="Attention Is All You Need",
        authors=["Ashish Vaswani"],
        publication_year=2017,
        content_hash=f"hash_in_{uuid4().hex}",
        file_size_bytes=1234,
        status="completed",
        stage="completed",
        is_persistent=True,
    )
    doc_non_persistent = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        folder_id=folder_in.id,
        filename="temp_session_only.pdf",
        title="Temp Non-Persistent Paper",
        authors=["Temp Author"],
        publication_year=2024,
        content_hash=f"hash_np_{uuid4().hex}",
        file_size_bytes=500,
        status="completed",
        stage="completed",
        is_persistent=False,
    )
    doc_out_folder = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        folder_id=folder_out.id,
        filename="other_folder.pdf",
        title="Out of Scope Paper",
        authors=["Other Author"],
        publication_year=2023,
        content_hash=f"hash_out_{uuid4().hex}",
        file_size_bytes=500,
        status="completed",
        stage="completed",
        is_persistent=True,
    )
    db_session.add_all([doc_in, doc_non_persistent, doc_out_folder])
    await db_session.flush()

    paper_in = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_in.id,
        node_type="Paper",
        canonical_name="attention is all you need",
        display_name="Attention Is All You Need",
        metadata_json={
            "year": 2017,
            "formulas": [
                {
                    "name": "Scaled Dot-Product Attention",
                    "latex": r"\text{Attention}(Q,K,V) = \text{softmax}(\frac{QK^T}{\sqrt{d_k}})V",
                }
            ],
        },
    )
    paper_np = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_non_persistent.id,
        node_type="Paper",
        canonical_name="temp non-persistent paper",
        display_name="Temp Non-Persistent Paper",
        metadata_json={"year": 2024},
    )
    paper_out = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_out_folder.id,
        node_type="Paper",
        canonical_name="out of scope paper",
        display_name="Out of Scope Paper",
        metadata_json={"year": 2023},
    )
    formula_in = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_in.id,
        node_type="Formula",
        canonical_name="scaled dot-product attention",
        display_name="Scaled Dot-Product Attention",
        description="Computes attention weights scaled by sqrt(d_k).",
        metadata_json={
            "latex": r"\text{Attention}(Q,K,V) = \text{softmax}(\frac{QK^T}{\sqrt{d_k}})V",
            "variables": ["Q", "K", "V", "d_k"],
        },
    )
    formula_np = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_non_persistent.id,
        node_type="Formula",
        canonical_name="temp softmax formula",
        display_name="Temp Softmax Formula",
        description="softmax(QK^T / sqrt(d_k))",
        metadata_json={"latex": r"\text{softmax}(\frac{QK^T}{\sqrt{d_k}})"},
    )
    formula_out = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_out_folder.id,
        node_type="Formula",
        canonical_name="other softmax formula",
        display_name="Other Softmax Formula",
        description="softmax(QK^T / sqrt(d_k))",
        metadata_json={"latex": r"\text{softmax}(\frac{QK^T}{\sqrt{d_k}})"},
    )
    db_session.add_all([paper_in, paper_np, paper_out, formula_in, formula_np, formula_out])
    await db_session.flush()

    edge_in = GraphEdgeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_in.id,
        source_node_id=formula_in.id,
        target_node_id=paper_in.id,
        edge_type="DEFINED_IN",
    )
    chunk_in = DocumentChunkModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_in.id,
        chunk_index=0,
        page_number=4,
        content="We compute Scaled Dot-Product Attention as softmax(QK^T / sqrt(d_k)) V.",
        bounding_boxes=[[72.0, 400.0, 520.0, 450.0]],
        token_count=14,
    )
    chunk_np = DocumentChunkModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_non_persistent.id,
        chunk_index=0,
        page_number=1,
        content="Non-persistent chunk mentioning softmax(QK^T / sqrt(d_k)).",
        bounding_boxes=[],
        token_count=8,
    )
    db_session.add_all([edge_in, chunk_in, chunk_np])
    await db_session.flush()

    rag = GraphRAGService()
    result = await rag.search_formulas(
        db=db_session,
        user_id=user.id,
        query="Scaled Dot-Product Attention scaling sqrt(d_k)",
        latex_query=r"\text{softmax}(\frac{QK^T}{\sqrt{d_k}})V",
        folder_id=folder_in.id,
        top_k=6,
    )

    assert result["status"] == "success"
    assert len(result["formulas"]) >= 1
    formula_ids = {f["node_id"] for f in result["formulas"]}
    assert str(formula_in.id) in formula_ids
    assert str(formula_np.id) not in formula_ids
    assert str(formula_out.id) not in formula_ids

    assert len(result["papers"]) == 1
    matched_paper = result["papers"][0]
    assert matched_paper["document_id"] == str(doc_in.id)
    assert matched_paper["node_id"] == str(paper_in.id)
    assert matched_paper["title"] == "Attention Is All You Need"

    assert len(result["evidence_chunks"]) == 1
    assert result["evidence_chunks"][0]["document_id"] == str(doc_in.id)

    # Guard cleanly for mock DBs
    mock_res = await rag.search_formulas(db=MagicMock(), user_id=user.id, query="softmax")
    assert mock_res["status"] == "success"
    assert mock_res["formulas"] == []
    assert mock_res["papers"] == []
    assert mock_res["evidence_chunks"] == []


@pytest.mark.asyncio
async def test_graph_agent_search_formula_in_graph_schema_tracing_and_attributions() -> None:
    """GraphAgent exposes flat search_formula_in_graph tool, wraps it in tracer.tool, and extracts attributions."""
    assert "search_formula_in_graph" in DEFAULT_GRAPH_AGENT_SYSTEM
    assert "spotlight_canvas_subgraph" in DEFAULT_GRAPH_AGENT_SYSTEM

    agent_probe = GraphAgent()
    flat_tools = {t["name"]: t for t in agent_probe.get_responses_tool_definitions()}
    assert "search_formula_in_graph" in flat_tools
    f_tool = flat_tools["search_formula_in_graph"]
    assert f_tool["type"] == "function"
    assert "function" not in f_tool
    assert "query" in f_tool["parameters"]["properties"]
    assert "latex_expression" in f_tool["parameters"]["properties"]
    assert "query" in f_tool["parameters"]["required"]

    nested_tools = {t["function"]["name"]: t for t in CHAT_COMPLETIONS_GRAPH_TOOLS}
    assert "search_formula_in_graph" in nested_tools

    doc_id = str(uuid4())
    paper_node_id = str(uuid4())
    formula_node_id = str(uuid4())
    chunk_id = str(uuid4())

    mock_rag = MagicMock()
    mock_rag.search_formulas = AsyncMock(
        return_value={
            "status": "success",
            "query": "Scaled Dot-Product Attention",
            "latex_query": r"\text{softmax}(\frac{QK^T}{\sqrt{d_k}})V",
            "formulas": [
                {
                    "id": formula_node_id,
                    "node_id": formula_node_id,
                    "name": "Scaled Dot-Product Attention",
                    "latex": r"\text{softmax}(\frac{QK^T}{\sqrt{d_k}})V",
                    "document_id": doc_id,
                    "paper_node_id": paper_node_id,
                    "paper_title": "Attention Is All You Need",
                    "score": 8.5,
                }
            ],
            "papers": [
                {
                    "id": paper_node_id,
                    "node_id": paper_node_id,
                    "document_id": doc_id,
                    "paper_id": doc_id,
                    "title": "Attention Is All You Need",
                    "name": "Attention Is All You Need",
                    "year": 2017,
                    "authors": ["Ashish Vaswani"],
                    "arxiv_id": "1706.03762",
                    "snippet": "Defines Scaled Dot-Product Attention.",
                    "score": 8.5,
                }
            ],
            "evidence_chunks": [
                {
                    "chunk_id": chunk_id,
                    "document_id": doc_id,
                    "document_title": "Attention Is All You Need",
                    "year": 2017,
                    "authors": ["Ashish Vaswani"],
                    "arxiv_id": "1706.03762",
                    "page_number": 4,
                    "chunk_text": "Attention(Q,K,V) = softmax(QK^T / sqrt(d_k))V.",
                    "score": 4.2,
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
                    "call_formula",
                    "search_formula_in_graph",
                    {
                        "query": "Scaled Dot-Product Attention",
                        "latex_expression": r"\text{softmax}(\frac{QK^T}{\sqrt{d_k}})V",
                    },
                )
            ),
            _build_stream(
                _make_tool_chunks(
                    "call_spotlight",
                    "spotlight_canvas_subgraph",
                    {"node_ids": [paper_node_id]},
                )
            ),
            _build_stream(
                _make_text_chunks(
                    "This equation is Scaled Dot-Product Attention from Attention Is All You Need."
                )
            ),
        ]
    )

    real_tracing = AITracingService(enabled=False)
    spy_tracing = MagicMock(wraps=real_tracing)
    agent = GraphAgent(graph_rag_service=mock_rag, openai_client=mock_client)
    agent.ai_tracing = spy_tracing

    events = [
        ev
        async for ev in agent.stream_chat(
            user_id=uuid4(),
            message="Which paper defines softmax(QK^T / sqrt(d_k))V?",
            db=MagicMock(),
        )
    ]

    mock_rag.search_formulas.assert_awaited_once()
    tool_span_names = [
        call.kwargs.get("name") or (call.args[0] if call.args else "")
        for call in spy_tracing.tool.call_args_list
    ]
    assert "tool.search_formula_in_graph" in tool_span_names
    assert any(e.get("event") == "graph_spotlight" for e in events)

    done_ev = next(e for e in events if e.get("event") == "done")
    attrs = done_ev["data"].get("source_attributions")
    assert isinstance(attrs, list) and len(attrs) >= 2
    source_types = {a["source_type"] for a in attrs}
    assert "library_graph" in source_types
    assert "library_pdf" in source_types
    assert any(a["node_id"] == paper_node_id and a["document_id"] == doc_id for a in attrs)

    followups = done_ev["data"].get("follow_up_suggestions")
    assert isinstance(followups, list) and 2 <= len(followups) <= 3
    assert all("[Cite:" not in s and "]" not in s for s in followups)


@pytest.mark.asyncio
async def test_schemas_accept_attachment_ids_quotes_and_expose_turn_metadata() -> None:
    """All 3 request and response schemas support attachment_ids, quotes, and turn metadata."""
    att_id = uuid4()
    quotes = [{"text": "Self-attention connects all positions.", "page": 2}]

    s_req = SessionChatMessageRequest(question="Explain?", attachment_ids=[att_id], quotes=quotes)
    g_req = GraphChatStreamRequest(message="Explain?", attachment_ids=[att_id], quotes=quotes)
    d_req = DraftChatStreamRequest(prompt="Explain?", attachment_ids=[att_id], quotes=quotes)
    assert s_req.attachment_ids == [att_id] and s_req.quotes == quotes
    assert g_req.attachment_ids == [att_id] and g_req.quotes == quotes
    assert d_req.attachment_ids == [att_id] and d_req.quotes == quotes

    for field in ("quotes_metadata", "attachments_metadata", "follow_up_suggestions"):
        assert field in SessionTurnItem.model_fields
        assert field in GraphMessageItem.model_fields
        assert field in DraftMessageItem.model_fields


@pytest.mark.asyncio
async def test_current_turn_input_image_and_turn2_text_summary_across_all_3_workspaces(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Turn 1 sends input_image + quotes and updates text_summary; Turn 2 history sends ONLY text summary; done emits follow_up_suggestions."""
    monkeypatch.setattr(config.settings, "STORAGE_DIR", tmp_path / "blobs")
    expected_b64 = base64.b64encode(PNG_BYTES).decode("ascii")
    sample_quotes = [
        {
            "text": "Scaled dot-product attention scales by 1/sqrt(d_k).",
            "page": 4,
            "source": "Vaswani 2017",
        }
    ]

    async def _upload_att(workspace_type: str, fname: str) -> str:
        res = await async_client.post(
            "/api/v1/attachments:upload",
            headers=auth_headers,
            data={"workspace_type": workspace_type},
            files={"file": (fname, PNG_BYTES, "image/png")},
        )
        assert res.status_code == 201, res.text
        return res.json()["data"]["id"]

    # ------------------------------------------------------------------
    # 1. /reading (SessionChatService + SocraticAgent)
    # ------------------------------------------------------------------
    att_reading_id = await _upload_att("reading", "eq_reading.png")

    doc_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Vision Reading Session"},
    )
    assert doc_res.status_code in (200, 201), doc_res.text
    reading_session_id = doc_res.json()["data"]["id"]

    # Seed a document & chunk in session so CRAG does not abstain
    sess_row = (
        await db_session.execute(
            select(ResearchSessionModel).where(ResearchSessionModel.id == UUID(reading_session_id))
        )
    ).scalar_one()
    r_doc = DocumentModel(
        id=uuid4(),
        user_id=sess_row.user_id,
        filename="attn.pdf",
        title="Attention Is All You Need",
        content_hash=f"r_{uuid4().hex}",
        file_size_bytes=512,
        status="completed",
        stage="completed",
        is_persistent=True,
    )
    db_session.add(r_doc)
    await db_session.flush()
    db_session.add(
        SessionDocumentModel(session_id=sess_row.id, document_id=r_doc.id, display_order=0)
    )
    db_session.add(
        DocumentChunkModel(
            id=uuid4(),
            user_id=sess_row.user_id,
            document_id=r_doc.id,
            chunk_index=0,
            page_number=4,
            content="Scaled Dot-Product Attention divides QK^T by sqrt(d_k) before softmax.",
            bounding_boxes=[[10.0, 10.0, 100.0, 40.0]],
            token_count=12,
        )
    )
    await db_session.commit()

    reading_captured_inputs: list = []

    def _reading_responses_create(**kwargs):
        if kwargs.get("stream"):
            reading_captured_inputs.append(kwargs.get("input"))
        return _build_stream(
            _make_text_chunks(
                "This image shows Scaled Dot-Product Attention dividing QK^T by sqrt(d_k) [Cite:1|Attention Scaling]."
            )
        )

    mock_reading_client = MagicMock()
    mock_reading_client.responses = MagicMock()
    mock_reading_client.responses.create = AsyncMock(side_effect=_reading_responses_create)

    with (
        patch(
            "api.services.session_chat_service.SessionChatService._resolve_active_model_and_client",
            new=AsyncMock(return_value=("gpt-6-luna", mock_reading_client)),
        ),
        patch(
            "api.services.session_chat_service.SessionChatService.retrieve_and_prepare_context",
            new=AsyncMock(
                return_value=(
                    [
                        {
                            "chunk_id": str(uuid4()),
                            "document_id": str(r_doc.id),
                            "document_title": "Attention Is All You Need",
                            "page_number": 4,
                            "content": "Scaled Dot-Product Attention divides QK^T by sqrt(d_k) before softmax.",
                            "bounding_boxes": [[10.0, 10.0, 100.0, 40.0]],
                            "rrf_score": 0.92,
                        }
                    ],
                    [
                        {
                            "citation_id": "cit_1",
                            "document_id": str(r_doc.id),
                            "document_title": "Attention Is All You Need",
                            "page_number": 4,
                            "bounding_boxes": [[10.0, 10.0, 100.0, 40.0]],
                            "score": 0.92,
                            "snippet": "Scaled Dot-Product Attention divides QK^T by sqrt(d_k).",
                            "concept_name": "Attention Scaling",
                        }
                    ],
                    False,
                )
            ),
        ),
    ):
        async with async_client.stream(
            "POST",
            f"/api/v1/sessions/{reading_session_id}/chat",
            headers=auth_headers,
            json={
                "question": "What formula is in this screenshot?",
                "attachment_ids": [att_reading_id],
                "quotes": sample_quotes,
            },
        ) as r1:
            assert r1.status_code == 200
            r1_raw = ""
            async for chunk in r1.aiter_text():
                r1_raw += chunk

        r1_events = _parse_sse_events(r1_raw)
        r1_done = next(payload for ev, payload in r1_events if ev == "done")
        assert isinstance(r1_done.get("follow_up_suggestions"), list)
        assert 2 <= len(r1_done["follow_up_suggestions"]) <= 3
        assert r1_done.get("quotes_metadata") == sample_quotes
        assert r1_done.get("attachments_metadata")
        assert r1_done["attachments_metadata"][0]["id"] == att_reading_id
        assert (
            r1_done["attachments_metadata"][0].get("text_summary")
            and "Scaled Dot-Product Attention" in r1_done["attachments_metadata"][0]["text_summary"]
        )

        # Verify Turn 1 input had input_image + quote text
        t1_user_msg = next(m for m in reading_captured_inputs[0] if m.get("role") == "user")
        assert isinstance(t1_user_msg["content"], list)
        assert any(
            b.get("type") == "input_image" and expected_b64 in b.get("image_url", "")
            for b in t1_user_msg["content"]
        )
        t1_text_block = next(b for b in t1_user_msg["content"] if b.get("type") == "input_text")
        assert "Scaled dot-product attention scales by 1/sqrt(d_k)." in t1_text_block["text"]

        # Verify ChatAttachmentModel.text_summary was updated
        db_session.expire_all()
        att_r_row = (
            await db_session.execute(
                select(ChatAttachmentModel).where(ChatAttachmentModel.id == UUID(att_reading_id))
            )
        ).scalar_one()
        assert att_r_row.text_summary and "Scaled Dot-Product Attention" in att_r_row.text_summary

        # Turn 2 without attachments
        async with async_client.stream(
            "POST",
            f"/api/v1/sessions/{reading_session_id}/chat",
            headers=auth_headers,
            json={"question": "Why is sqrt(d_k) needed?"},
        ) as r2:
            assert r2.status_code == 200
            async for _ in r2.aiter_text():
                pass

        t2_msgs = reading_captured_inputs[1]
        prior_msgs = [m for m in t2_msgs if m.get("role") in ("user", "assistant")][:-1]
        serialized_prior = json.dumps(prior_msgs)
        assert "input_image" not in serialized_prior
        assert expected_b64 not in serialized_prior
        assert "[Attached Image Summary:" in serialized_prior
        assert "eq_reading.png" in serialized_prior

    # Verify GET /sessions/{id}/messages exposes metadata
    r_hist = await async_client.get(
        f"/api/v1/sessions/{reading_session_id}/messages", headers=auth_headers
    )
    assert r_hist.status_code == 200
    r_turns = r_hist.json()["data"]
    assert r_turns[0]["quotes_metadata"] == sample_quotes
    assert r_turns[0]["attachments_metadata"][0]["id"] == att_reading_id
    assert len(r_turns[0]["follow_up_suggestions"]) >= 2

    # ------------------------------------------------------------------
    # 2. /graph (stream_graph_chat + GraphAgent)
    # ------------------------------------------------------------------
    att_graph_id = await _upload_att("graph", "eq_graph.png")
    graph_captured_inputs: list = []

    async def _graph_responses_create(**kwargs):
        if kwargs.get("stream"):
            graph_captured_inputs.append(kwargs.get("input"))
        return _build_stream(_make_text_chunks("Graph analysis of Scaled Dot-Product Attention."))

    mock_graph_client = MagicMock()
    mock_graph_client.responses = MagicMock()
    mock_graph_client.responses.create = AsyncMock(side_effect=_graph_responses_create)

    orig_graph_init = GraphAgent.__init__

    def _patched_graph_init(self, *args, **kwargs):
        orig_graph_init(self, *args, **kwargs)
        self.openai_client = mock_graph_client

    with patch.object(GraphAgent, "__init__", _patched_graph_init):
        async with async_client.stream(
            "POST",
            "/api/v1/library/graph/chat:stream",
            headers=auth_headers,
            json={
                "message": "Find which paper defines this formula",
                "attachment_ids": [att_graph_id],
                "quotes": sample_quotes,
            },
        ) as g1:
            assert g1.status_code == 200
            g1_raw = ""
            async for chunk in g1.aiter_text():
                g1_raw += chunk

        g1_events = _parse_sse_events(g1_raw)
        g_thread_id = next(p["thread_id"] for ev, p in g1_events if ev == "thread")
        g1_done = next(p for ev, p in g1_events if ev == "done")
        assert isinstance(g1_done.get("follow_up_suggestions"), list)
        assert 2 <= len(g1_done["follow_up_suggestions"]) <= 3
        assert g1_done.get("quotes_metadata") == sample_quotes
        assert g1_done.get("attachments_metadata")
        assert g1_done["attachments_metadata"][0]["id"] == att_graph_id
        assert (
            g1_done["attachments_metadata"][0].get("text_summary")
            and "Scaled Dot-Product Attention" in g1_done["attachments_metadata"][0]["text_summary"]
        )

        g_t1_user = next(m for m in graph_captured_inputs[0] if m.get("role") == "user")
        assert isinstance(g_t1_user["content"], list)
        assert any(
            b.get("type") == "input_image" and expected_b64 in b.get("image_url", "")
            for b in g_t1_user["content"]
        )
        g_t1_text = next(b for b in g_t1_user["content"] if b.get("type") == "input_text")
        assert "Scaled dot-product attention scales by 1/sqrt(d_k)." in g_t1_text["text"]

        # Turn 2 on same graph thread
        async with async_client.stream(
            "POST",
            "/api/v1/library/graph/chat:stream",
            headers=auth_headers,
            json={
                "message": "Compare it with additive attention",
                "thread_id": g_thread_id,
            },
        ) as g2:
            assert g2.status_code == 200
            async for _ in g2.aiter_text():
                pass

        g_t2_msgs = graph_captured_inputs[1]
        g_prior = [m for m in g_t2_msgs if m.get("role") in ("user", "assistant")][:-1]
        g_prior_str = json.dumps(g_prior)
        assert "input_image" not in g_prior_str
        assert expected_b64 not in g_prior_str
        assert "[Attached Image Summary:" in g_prior_str
        assert "eq_graph.png" in g_prior_str

    g_hist = await async_client.get(
        f"/api/v1/library/graph/threads/{g_thread_id}/messages", headers=auth_headers
    )
    assert g_hist.status_code == 200
    g_msgs = g_hist.json()["data"]
    assert g_msgs[0]["quotes_metadata"] == sample_quotes
    assert g_msgs[0]["attachments_metadata"][0]["id"] == att_graph_id
    assert len(g_msgs[1]["follow_up_suggestions"]) >= 2

    # ------------------------------------------------------------------
    # 3. /writing (DraftService.stream_chat_assist + LatexCoauthorAgent)
    # ------------------------------------------------------------------
    att_writing_id = await _upload_att("writing", "eq_writing.png")
    draft_res = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Vision Writing Draft", "content": "\\section{Method}"},
    )
    assert draft_res.status_code == 201
    draft_id = draft_res.json()["data"]["id"]

    writing_captured_inputs: list = []

    async def _writing_responses_create(**kwargs):
        if kwargs.get("stream"):
            writing_captured_inputs.append(kwargs.get("input"))
        return _build_stream(
            _make_text_chunks("Added Scaled Dot-Product Attention equation to LaTeX.")
        )

    mock_writing_client = MagicMock()
    mock_writing_client.responses = MagicMock()
    mock_writing_client.responses.create = AsyncMock(side_effect=_writing_responses_create)

    orig_coauthor_init = LatexCoauthorAgent.__init__

    def _patched_coauthor_init(self, *args, **kwargs):
        orig_coauthor_init(self, *args, **kwargs)
        self.openai_client = mock_writing_client

    with patch.object(LatexCoauthorAgent, "__init__", _patched_coauthor_init):
        async with async_client.stream(
            "POST",
            f"/api/v1/drafts/{draft_id}/chat:stream",
            headers=auth_headers,
            json={
                "prompt": "Transcribe this formula into LaTeX",
                "attachment_ids": [att_writing_id],
                "quotes": sample_quotes,
            },
        ) as w1:
            assert w1.status_code == 200
            w1_raw = ""
            async for chunk in w1.aiter_text():
                w1_raw += chunk

        w1_events = _parse_sse_events(w1_raw)
        w_thread_id = next(p["thread_id"] for ev, p in w1_events if ev == "thread")
        w1_done = next(p for ev, p in w1_events if ev == "done")
        assert isinstance(w1_done.get("follow_up_suggestions"), list)
        assert 2 <= len(w1_done["follow_up_suggestions"]) <= 3
        assert w1_done.get("quotes_metadata") == sample_quotes
        assert w1_done.get("attachments_metadata")
        assert w1_done["attachments_metadata"][0]["id"] == att_writing_id
        assert (
            w1_done["attachments_metadata"][0].get("text_summary")
            and "Scaled Dot-Product Attention" in w1_done["attachments_metadata"][0]["text_summary"]
        )

        w_t1_user = next(m for m in writing_captured_inputs[0] if m.get("role") == "user")
        assert isinstance(w_t1_user["content"], list)
        assert any(
            b.get("type") == "input_image" and expected_b64 in b.get("image_url", "")
            for b in w_t1_user["content"]
        )
        w_t1_text = next(b for b in w_t1_user["content"] if b.get("type") == "input_text")
        assert "Scaled dot-product attention scales by 1/sqrt(d_k)." in w_t1_text["text"]

        # Turn 2 on same writing thread
        async with async_client.stream(
            "POST",
            f"/api/v1/drafts/{draft_id}/chat:stream",
            headers=auth_headers,
            json={
                "prompt": "Add a caption under that equation",
                "thread_id": w_thread_id,
            },
        ) as w2:
            assert w2.status_code == 200
            async for _ in w2.aiter_text():
                pass

        w_t2_msgs = writing_captured_inputs[1]
        w_prior = [m for m in w_t2_msgs if m.get("role") in ("user", "assistant")][:-1]
        w_prior_str = json.dumps(w_prior)
        assert "input_image" not in w_prior_str
        assert expected_b64 not in w_prior_str
        assert "[Attached Image Summary:" in w_prior_str
        assert "eq_writing.png" in w_prior_str

    w_hist = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads/{w_thread_id}/messages", headers=auth_headers
    )
    assert w_hist.status_code == 200
    w_msgs = w_hist.json()["data"]
    assert w_msgs[0]["quotes_metadata"] == sample_quotes
    assert w_msgs[0]["attachments_metadata"][0]["id"] == att_writing_id
    assert len(w_msgs[1]["follow_up_suggestions"]) >= 2


@pytest.mark.asyncio
async def test_mock_llm_handles_multimodal_list_input_and_followups_across_agents(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """LocalMockOpenAIClient handles multimodal content: list[dict] in Responses & Chat Completions and emits follow_up_suggestions."""
    monkeypatch.setattr(config.settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(config.settings, "LLM_PROVIDER", "mock")
    monkeypatch.setattr(config.settings, "OPENAI_API_KEY", None)

    client = LocalMockOpenAIClient()
    b64 = base64.b64encode(PNG_BYTES).decode("ascii")
    img_block = {"type": "input_image", "image_url": f"data:image/png;base64,{b64}"}

    # Direct Responses & Chat Completions multimodal safety check
    resp_stream = await client.responses.create(
        model="gpt-6-luna",
        input=[
            {"role": "developer", "content": "Graph assistant"},
            {
                "role": "user",
                "content": [{"type": "input_text", "text": "Decode formula"}, img_block],
            },
        ],
        stream=True,
    )
    chunks = [c async for c in resp_stream]
    assert any(c.type == "response.output_text.delta" for c in chunks)

    chat_stream = await client.chat.completions.create(
        model="gpt-6-luna",
        messages=[
            {"role": "system", "content": "Socratic assistant"},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Explain figure"},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                ],
            },
        ],
        stream=True,
    )
    chat_chunks = [c async for c in chat_stream]
    assert any(c.type == "response.output_text.delta" for c in chat_chunks)

    # All 3 agents emit follow_up_suggestions in mock mode with current_turn_images & quotes
    quotes = [{"text": "Softmax normalizes attention scores.", "page": 3}]

    s_agent = SocraticAgent(openai_client=client)
    s_events = [
        e
        async for e in s_agent.execute_turn(
            user_query="Explain this equation",
            session_id=str(uuid4()),
            current_turn_images=[img_block],
            quotes=quotes,
        )
    ]
    s_done = next(e for e in s_events if e.get("type") == "done")
    assert 2 <= len(s_done.get("follow_up_suggestions", [])) <= 3

    g_agent = GraphAgent(openai_client=client)
    g_events = [
        e
        async for e in g_agent.stream_chat(
            user_id=uuid4(),
            message="Search this formula in graph",
            current_turn_images=[img_block],
            quotes=quotes,
        )
    ]
    g_done = next(e for e in g_events if e.get("event") == "done")
    assert 2 <= len(g_done["data"].get("follow_up_suggestions", [])) <= 3

    c_agent = LatexCoauthorAgent(openai_client=client)
    c_events = [
        e
        async for e in c_agent.run_stream(
            draft_id=uuid4(),
            user_id=uuid4(),
            message="Write LaTeX for this formula",
            main_tex="\\documentclass{article}\\begin{document}Hi\\end{document}",
            workspace_dir=tmp_path,
            current_turn_images=[img_block],
            quotes=quotes,
        )
    ]
    c_done = next(e for e in c_events if (e.get("event") or e.get("type")) == "done")
    assert 2 <= len(c_done["data"].get("follow_up_suggestions", [])) <= 3


@pytest.mark.asyncio
async def test_invalid_or_unowned_attachment_id_returns_404_before_streaming_and_camel_case_quotes(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid/unowned attachment_id returns HTTP 404 before streaming on /reading & /writing, and camelCase quote keys render properly."""
    from api.services.chat_attachment_service import format_quotes_context

    monkeypatch.setattr(config.settings, "STORAGE_DIR", tmp_path / "blobs")

    # 1. CamelCase quote key support
    formatted = format_quotes_context(
        [
            {
                "text": "Multi-head attention projects Q, K, V.",
                "sourceLabel": "Vaswani 2017",
                "pageNumber": 4,
            },
            {"text": "We evaluate on WMT14.", "filePath": "sections/experiments.tex"},
        ]
    )
    assert "(Vaswani 2017, p.4)" in formatted
    assert "(sections/experiments.tex)" in formatted

    # 2. Register a second user and upload an attachment owned by user B
    other_res = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"other_att.{uuid4().hex[:8]}@vnu.edu.vn",
            "password": "Password123!",
            "full_name": "Other Att User",
        },
    )
    assert other_res.status_code in (200, 201)
    other_body = other_res.json()
    other_data = other_body.get("data", other_body)
    other_token = other_data.get("access_token") or other_data.get("tokens", {}).get(
        "access_token", ""
    )
    other_headers = {"Authorization": f"Bearer {other_token}"}

    upload_b = await async_client.post(
        "/api/v1/attachments:upload",
        headers=other_headers,
        data={"workspace_type": "reading"},
        files={"file": ("secret.png", PNG_BYTES, "image/png")},
    )
    assert upload_b.status_code == 201
    unowned_att_id = upload_b.json()["data"]["id"]

    # Create session & draft owned by user A
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Pre-stream 404 Check"},
    )
    assert sess_res.status_code in (200, 201)
    session_id = sess_res.json()["data"]["id"]

    draft_res = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Pre-stream 404 Draft", "content": "\\section{Intro}"},
    )
    assert draft_res.status_code == 201
    draft_id = draft_res.json()["data"]["id"]

    for bad_id in (str(uuid4()), unowned_att_id):
        r_resp = await async_client.post(
            f"/api/v1/sessions/{session_id}/messages",
            headers=auth_headers,
            json={"question": "Check attachment", "attachment_ids": [bad_id]},
        )
        assert r_resp.status_code == 404, r_resp.text

        w_resp = await async_client.post(
            f"/api/v1/drafts/{draft_id}/chat:stream",
            headers=auth_headers,
            json={"prompt": "Check attachment", "attachment_ids": [bad_id]},
        )
        assert w_resp.status_code == 404, w_resp.text

        g_resp = await async_client.post(
            "/api/v1/library/graph/chat:stream",
            headers=auth_headers,
            json={"message": "Check attachment", "attachment_ids": [bad_id]},
        )
        assert g_resp.status_code == 404, g_resp.text
