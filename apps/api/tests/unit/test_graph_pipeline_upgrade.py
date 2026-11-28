"""Tests for Deep Track 3 /graph pipeline, GPT-6 extraction, community summaries, and retrieval-only mode."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from api.core.config import settings
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.graph import FolderCommunitySummaryModel, GraphEdgeModel, GraphNodeModel
from api.db.models.user import UserModel
from api.services.document_service import DocumentService
from api.services.folder_service import FolderService
from api.services.graph_extraction_service import GraphExtractionService
from api.services.graph_rag_service import GraphRAGService
from api.v1.endpoints.documents import (
    run_graph_extraction_background,
    run_graph_prune_background,
)
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_graph_extraction_skips_non_persistent_or_unchunked_docs(monkeypatch):
    """Non-persistent reading uploads never pollute graph_nodes with filename stubs."""
    doc_id = uuid4()
    user_id = uuid4()

    ephemeral_doc = SimpleNamespace(
        id=doc_id,
        user_id=user_id,
        filename="temp_reading.pdf",
        title="Temp Reading",
        is_persistent=False,
        folder_id=None,
        content_hash="",
    )

    mock_session = AsyncMock()
    chunks_res = MagicMock()
    chunks_res.scalars.return_value = MagicMock(all=MagicMock(return_value=[]))
    doc_res = MagicMock()
    doc_res.scalar_one_or_none.return_value = ephemeral_doc
    mock_session.execute = AsyncMock(side_effect=[doc_res, chunks_res])

    class _Ctx:
        async def __aenter__(self):
            return mock_session

        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr("api.db.session.AsyncSessionLocal", lambda: _Ctx())

    extractor = MagicMock()
    extractor.extract_paper_entities = AsyncMock(
        side_effect=AssertionError("Must not extract ephemeral doc")
    )
    extractor.ingest_paper_graph = AsyncMock()

    await run_graph_extraction_background(
        document_id=doc_id,
        user_id=user_id,
        graph_extraction_service=extractor,
    )
    assert extractor.extract_paper_entities.await_count == 0
    # Must exit right after querying DocumentModel without querying chunks
    assert mock_session.execute.await_count == 1


@pytest.mark.asyncio
async def test_graph_extraction_skips_persistent_doc_without_chunks_or_pdf_text(monkeypatch):
    """Persistent doc before :parse completes (0 chunks, no readable blob) skips stub extraction."""
    doc_id = uuid4()
    user_id = uuid4()

    unparsed_doc = SimpleNamespace(
        id=doc_id,
        user_id=user_id,
        filename="not_parsed_yet.pdf",
        title="Not Parsed Yet",
        is_persistent=True,
        folder_id=None,
        content_hash="",
    )

    mock_session = AsyncMock()
    doc_res = MagicMock()
    doc_res.scalar_one_or_none.return_value = unparsed_doc
    chunks_res = MagicMock()
    chunks_res.scalars.return_value = MagicMock(all=MagicMock(return_value=[]))
    mock_session.execute = AsyncMock(side_effect=[doc_res, chunks_res])

    class _Ctx:
        async def __aenter__(self):
            return mock_session

        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr("api.db.session.AsyncSessionLocal", lambda: _Ctx())

    extractor = MagicMock()
    extractor.extract_paper_entities = AsyncMock(
        side_effect=AssertionError("Must not index filename stub before chunks exist")
    )
    extractor.ingest_paper_graph = AsyncMock()

    await run_graph_extraction_background(
        document_id=doc_id,
        user_id=user_id,
        graph_extraction_service=extractor,
    )
    assert extractor.extract_paper_entities.await_count == 0
    assert extractor.ingest_paper_graph.await_count == 0


@pytest.mark.asyncio
async def test_graph_extraction_uses_gpt6_dispatch_params_without_temperature(monkeypatch):
    """_call_openai_structured_extraction resolves gpt-6-luna without hardcoded temperature=0.0."""
    monkeypatch.setattr(settings, "OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", SecretStr("sk-test-graph-key"))

    captured: list[dict] = []

    async def _fake_create(**kwargs):
        captured.append(kwargs)
        payload = {
            "entities": [
                {
                    "type": "Paper",
                    "name": "RoPE",
                    "description": None,
                    "page_number": 1,
                    "context_tuple": None,
                }
            ],
            "relations": [],
            "formulas": [],
            "concepts": [],
        }
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))],
            usage={"prompt_tokens": 40, "completion_tokens": 25, "total_tokens": 65},
        )

    fake_client = MagicMock()
    fake_client.chat = MagicMock()
    fake_client.chat.completions = MagicMock()
    fake_client.chat.completions.create = AsyncMock(side_effect=_fake_create)

    svc = GraphExtractionService(openai_client=fake_client)
    res = await svc._call_openai_structured_extraction(
        "RoFormer introduces rotary position embeddings."
    )

    assert res is not None and len(res.entities) == 1
    assert captured[0]["model"] == "gpt-6-luna"
    assert "temperature" not in captured[0]


@pytest.mark.asyncio
async def test_graph_extraction_uses_openai_client_factory_when_client_none(monkeypatch):
    """When openai_client is None, _call_openai_structured_extraction uses create_async_openai_client."""
    monkeypatch.setattr(settings, "OPENAI_MODEL", "gpt-6-astra")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", SecretStr("sk-test-factory-key"))

    captured: list[dict] = []

    async def _fake_create(**kwargs):
        captured.append(kwargs)
        payload = {
            "entities": [
                {
                    "type": "Method",
                    "name": "FlashAttention-2",
                    "description": None,
                    "page_number": 1,
                    "context_tuple": None,
                }
            ],
            "relations": [],
            "formulas": [],
            "concepts": [],
        }
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))],
            usage={"prompt_tokens": 30, "completion_tokens": 20, "total_tokens": 50},
        )

    factory_client = MagicMock()
    factory_client.chat = MagicMock()
    factory_client.chat.completions = MagicMock()
    factory_client.chat.completions.create = AsyncMock(side_effect=_fake_create)

    factory_mock = MagicMock(return_value=factory_client)
    monkeypatch.setattr(
        "api.services.openai_client_factory.create_async_openai_client",
        factory_mock,
    )

    svc = GraphExtractionService(openai_client=None)
    res = await svc._call_openai_structured_extraction(
        "FlashAttention-2 improves work partitioning."
    )

    assert res is not None and len(res.entities) == 1
    assert factory_mock.call_count == 1
    assert captured[0]["model"] == "gpt-6-astra"
    assert "temperature" not in captured[0]
    assert captured[0].get("reasoning_effort") in ("low", "medium", "high")


@pytest.mark.asyncio
async def test_query_graph_synthesize_false_skips_nested_llm_and_keeps_document_id(monkeypatch):
    """GraphRAGService.query_graph(..., synthesize=False) returns subgraph + document_id with 0 LLM calls."""
    svc = GraphRAGService()
    doc_id = uuid4()
    node_id = uuid4()

    monkeypatch.setattr(
        svc,
        "_call_openai_synthesis",
        AsyncMock(side_effect=AssertionError("Must not call synthesis LLM when synthesize=False")),
    )
    monkeypatch.setattr(
        svc,
        "_execute_2_step_cte",
        AsyncMock(
            return_value={
                "nodes": [
                    {
                        "id": str(node_id),
                        "document_id": str(doc_id),
                        "type": "Paper",
                        "name": "FlashAttention",
                        "role": "prior_work",
                        "metadata": {"paper_id": str(doc_id), "document_id": str(doc_id)},
                    }
                ],
                "edges": [],
                "evidence": [
                    {
                        "chunk_id": "c1",
                        "document_id": str(doc_id),
                        "page_number": 1,
                        "chunk_text": "SRAM",
                    }
                ],
            }
        ),
    )

    out = await svc.query_graph(
        db=AsyncMock(),
        user_id=uuid4(),
        query="FlashAttention SRAM",
        mode="local",
        synthesize=False,
    )

    assert out["answer"] == ""
    assert out["subgraph"]["nodes"][0]["document_id"] == str(doc_id)
    assert out["subgraph"]["nodes"][0]["metadata"]["paper_id"] == str(doc_id)


@pytest.mark.asyncio
async def test_parse_document_background_triggers_graph_extraction_when_persistent(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    """After :parse commits COMPLETED, if doc.is_persistent is True, trigger graph extraction."""
    user = UserModel(
        id=uuid4(),
        email=f"parse.graph.{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="TS. Parse Graph",
        role="scholar",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()

    doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="persistent_parse.pdf",
        title="Persistent Parse Paper",
        content_hash="hash_persistent_parse_01",
        file_size_bytes=1024,
        status="uploaded",
        stage="queued",
        progress=0,
        is_persistent=True,
        access_status="open_access_pdf",
    )
    db_session.add(doc)
    await db_session.commit()

    storage = MagicMock()
    storage.blob_exists = AsyncMock(return_value=True)
    storage.read_blob = AsyncMock(return_value=b"%PDF-1.4\nfake")

    extracted_chunk = SimpleNamespace(
        id=uuid4(),
        chunk_index=0,
        page_number=1,
        content="FlashAttention tiles attention on SRAM.",
        bounding_boxes_raw=[[0.0, 0.0, 100.0, 20.0]],
        token_count=8,
    )
    chunk_extractor = MagicMock()
    chunk_extractor.extract_chunks = MagicMock(return_value=[extracted_chunk])

    doc_svc = DocumentService(storage=storage, chunk_extractor=chunk_extractor)
    monkeypatch.setattr(doc_svc, "_get_or_init_embedding_service", lambda: None)
    monkeypatch.setattr(doc_svc, "_precompute_summary_if_missing", AsyncMock())

    with patch(
        "api.v1.endpoints.documents.run_graph_extraction_background",
        new_callable=AsyncMock,
    ) as mock_extract_bg:
        await doc_svc._run_parse_document_background(
            session=db_session,
            document_id=doc.id,
            user_id=user.id,
        )

    assert mock_extract_bg.await_count == 1
    assert mock_extract_bg.call_args.kwargs["document_id"] == doc.id
    assert mock_extract_bg.call_args.kwargs["user_id"] == user.id


@pytest.mark.asyncio
async def test_parse_document_background_skips_graph_extraction_when_ephemeral(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    """After :parse commits COMPLETED, ephemeral docs (is_persistent=False) do not trigger extraction."""
    user = UserModel(
        id=uuid4(),
        email=f"parse.ephem.{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="TS. Parse Ephemeral",
        role="scholar",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()

    doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="ephemeral_parse.pdf",
        title="Ephemeral Parse Paper",
        content_hash="hash_ephemeral_parse_01",
        file_size_bytes=1024,
        status="uploaded",
        stage="queued",
        progress=0,
        is_persistent=False,
        access_status="open_access_pdf",
    )
    db_session.add(doc)
    await db_session.commit()

    storage = MagicMock()
    storage.blob_exists = AsyncMock(return_value=True)
    storage.read_blob = AsyncMock(return_value=b"%PDF-1.4\nfake")

    extracted_chunk = SimpleNamespace(
        id=uuid4(),
        chunk_index=0,
        page_number=1,
        content="Ephemeral reading chunk.",
        bounding_boxes_raw=[[0.0, 0.0, 100.0, 20.0]],
        token_count=4,
    )
    chunk_extractor = MagicMock()
    chunk_extractor.extract_chunks = MagicMock(return_value=[extracted_chunk])

    doc_svc = DocumentService(storage=storage, chunk_extractor=chunk_extractor)
    monkeypatch.setattr(doc_svc, "_get_or_init_embedding_service", lambda: None)
    monkeypatch.setattr(doc_svc, "_precompute_summary_if_missing", AsyncMock())

    with patch(
        "api.v1.endpoints.documents.run_graph_extraction_background",
        new_callable=AsyncMock,
    ) as mock_extract_bg:
        await doc_svc._run_parse_document_background(
            session=db_session,
            document_id=doc.id,
            user_id=user.id,
        )

    assert mock_extract_bg.await_count == 0


@pytest.mark.asyncio
async def test_graph_rag_excludes_ephemeral_docs_and_enriches_paper_document_id(
    db_session: AsyncSession,
):
    """CTE and global scan exclude is_persistent=False docs and enrich Paper nodes with document_id/paper_id."""
    user = UserModel(
        id=uuid4(),
        email=f"guard.rag.{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="TS. Guard RAG",
        role="scholar",
        is_active=True,
    )
    folder = FolderModel(id=uuid4(), user_id=user.id, name="Guard Folder")
    db_session.add_all([user, folder])
    await db_session.flush()

    doc_persistent = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        folder_id=folder.id,
        filename="persistent_attn.pdf",
        title="Persistent Attention Paper",
        content_hash=f"hash_p_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        status="completed",
        is_persistent=True,
    )
    doc_ephemeral = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        folder_id=folder.id,
        filename="ephemeral_attn.pdf",
        title="Ephemeral Attention Leak",
        content_hash=f"hash_e_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        status="completed",
        is_persistent=False,
    )
    db_session.add_all([doc_persistent, doc_ephemeral])
    await db_session.flush()

    node_persistent = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_persistent.id,
        node_type="Paper",
        canonical_name="persistent attention paper",
        display_name="Persistent Attention Paper",
        metadata_json={"year": 2023},
    )
    node_ephemeral = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_ephemeral.id,
        node_type="Paper",
        canonical_name="ephemeral attention leak",
        display_name="Ephemeral Attention Leak",
        metadata_json={"year": 2024},
    )
    db_session.add_all([node_persistent, node_ephemeral])
    await db_session.flush()

    svc = GraphRAGService(embedding_service=None)
    local_res = await svc.query_graph(
        db=db_session,
        user_id=user.id,
        query="Attention",
        mode="local",
        folder_id=folder.id,
        synthesize=False,
    )
    local_names = {n["name"] for n in local_res["subgraph"]["nodes"]}
    assert "Persistent Attention Paper" in local_names
    assert "Ephemeral Attention Leak" not in local_names

    p_node = next(
        n for n in local_res["subgraph"]["nodes"] if n["name"] == "Persistent Attention Paper"
    )
    assert p_node["document_id"] == str(doc_persistent.id)
    assert p_node["metadata"]["paper_id"] == str(doc_persistent.id)

    global_res = await svc.query_graph(
        db=db_session,
        user_id=user.id,
        query="Attention",
        mode="global",
        folder_id=folder.id,
        synthesize=False,
    )
    global_names = {n["name"] for n in global_res["subgraph"]["nodes"]}
    assert "Persistent Attention Paper" in global_names
    assert "Ephemeral Attention Leak" not in global_names


@pytest.mark.asyncio
async def test_refresh_folder_community_summary_and_folder_service_lifecycle(
    db_session: AsyncSession,
):
    """FolderService assign/remove/delete & prune keep FolderCommunitySummaryModel synchronized."""
    user = UserModel(
        id=uuid4(),
        email=f"comm.life.{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="TS. Community Lifecycle",
        role="scholar",
        is_active=True,
    )
    folder_a = FolderModel(id=uuid4(), user_id=user.id, name="Folder A")
    folder_b = FolderModel(id=uuid4(), user_id=user.id, name="Folder B")
    db_session.add_all([user, folder_a, folder_b])
    await db_session.flush()

    doc_1 = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        folder_id=None,
        filename="rope.pdf",
        title="RoFormer: Enhanced Transformer with Rotary Position Embedding",
        content_hash=f"hash_r_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        status="completed",
        is_persistent=True,
    )
    db_session.add(doc_1)
    await db_session.flush()

    node_paper = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_1.id,
        node_type="Paper",
        canonical_name="roformer",
        display_name="RoFormer",
    )
    node_method = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_1.id,
        node_type="Method",
        canonical_name="rotary position embedding",
        display_name="Rotary Position Embedding",
    )
    db_session.add_all([node_paper, node_method])
    await db_session.flush()

    edge = GraphEdgeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_1.id,
        source_node_id=node_paper.id,
        target_node_id=node_method.id,
        edge_type="PROPOSES",
    )
    db_session.add(edge)
    await db_session.commit()

    rag_svc = GraphRAGService()
    root_summary = await rag_svc.refresh_folder_community_summary(
        db=db_session,
        user_id=user.id,
        folder_id=None,
    )
    assert root_summary is not None
    assert "RoFormer" in root_summary.summary_text or "Rotary" in root_summary.summary_text

    folder_svc = FolderService(db=db_session)
    # 1. Assign doc_1 from root (None) -> folder_a
    await folder_svc.assign_documents(
        user_id=user.id, folder_id=folder_a.id, document_ids=[doc_1.id]
    )

    sum_a = (
        await db_session.execute(
            select(FolderCommunitySummaryModel).where(
                FolderCommunitySummaryModel.user_id == user.id,
                FolderCommunitySummaryModel.folder_id == folder_a.id,
            )
        )
    ).scalar_one_or_none()
    assert sum_a is not None
    assert "RoFormer" in sum_a.summary_text

    sum_root_after_move = (
        await db_session.execute(
            select(FolderCommunitySummaryModel).where(
                FolderCommunitySummaryModel.user_id == user.id,
                FolderCommunitySummaryModel.folder_id.is_(None),
            )
        )
    ).scalar_one_or_none()
    assert sum_root_after_move is None

    # 2. Remove doc_1 from folder_a -> back to root (None)
    await folder_svc.remove_documents(
        user_id=user.id, folder_id=folder_a.id, document_ids=[doc_1.id]
    )

    sum_a_after_remove = (
        await db_session.execute(
            select(FolderCommunitySummaryModel).where(
                FolderCommunitySummaryModel.user_id == user.id,
                FolderCommunitySummaryModel.folder_id == folder_a.id,
            )
        )
    ).scalar_one_or_none()
    assert sum_a_after_remove is None

    sum_root_restored = (
        await db_session.execute(
            select(FolderCommunitySummaryModel).where(
                FolderCommunitySummaryModel.user_id == user.id,
                FolderCommunitySummaryModel.folder_id.is_(None),
            )
        )
    ).scalar_one_or_none()
    assert sum_root_restored is not None

    # 3. Assign to folder_b, then delete folder_b -> doc_1 returns to root, root summary refreshed
    await folder_svc.assign_documents(
        user_id=user.id, folder_id=folder_b.id, document_ids=[doc_1.id]
    )
    await folder_svc.delete_folder(user_id=user.id, folder_id=folder_b.id)

    sum_b_after_del = (
        await db_session.execute(
            select(FolderCommunitySummaryModel).where(
                FolderCommunitySummaryModel.user_id == user.id,
                FolderCommunitySummaryModel.folder_id == folder_b.id,
            )
        )
    ).scalar_one_or_none()
    assert sum_b_after_del is None

    sum_root_after_del = (
        await db_session.execute(
            select(FolderCommunitySummaryModel).where(
                FolderCommunitySummaryModel.user_id == user.id,
                FolderCommunitySummaryModel.folder_id.is_(None),
            )
        )
    ).scalar_one_or_none()
    assert sum_root_after_del is not None


@pytest.mark.asyncio
async def test_run_graph_prune_background_refreshes_community_summary(monkeypatch):
    """run_graph_prune_background captures doc.folder_id before pruning and refreshes community summary."""
    doc_id = uuid4()
    user_id = uuid4()
    folder_id = uuid4()

    mock_session = AsyncMock()
    mock_session.scalar = AsyncMock(return_value=folder_id)

    class _Ctx:
        async def __aenter__(self):
            return mock_session

        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr("api.db.session.AsyncSessionLocal", lambda: _Ctx())

    extractor = MagicMock()
    extractor.prune_document_graph = AsyncMock(return_value={"edges_deleted": 1, "nodes_pruned": 1})

    refresh_mock = AsyncMock(return_value=None)
    monkeypatch.setattr(GraphRAGService, "refresh_folder_community_summary", refresh_mock)

    await run_graph_prune_background(
        document_id=doc_id,
        user_id=user_id,
        graph_extraction_service=extractor,
    )

    extractor.prune_document_graph.assert_awaited_once()
    refresh_mock.assert_awaited_once_with(
        db=mock_session,
        user_id=user_id,
        folder_id=folder_id,
    )
    assert mock_session.commit.await_count == 1


@pytest.mark.asyncio
async def test_graph_agent_parallel_tools_prompt_caching_and_no_double_llm():
    """GraphAgent disables nested synthesis, uses developer prefix + prompt_cache_key, and tracks parallel calls."""
    from api.agents.graph_agent import GraphAgent

    mock_rag = MagicMock()
    mock_rag.query_graph = AsyncMock(
        return_value={
            "mode_used": "hybrid",
            "answer": "",
            "subgraph": {
                "nodes": [{"id": "n1", "document_id": "d1", "type": "Paper", "name": "LoRA"}],
                "edges": [],
            },
            "evidence_chunks": [],
        }
    )

    def _item(iid, cid, name):
        return SimpleNamespace(type="function_call", id=iid, call_id=cid, name=name, arguments="")

    turn1 = [
        SimpleNamespace(
            type="response.output_item.added",
            item=_item("gi1", "gc1", "search_knowledge_graph"),
        ),
        SimpleNamespace(
            type="response.output_item.added",
            item=_item("gi2", "gc2", "search_arxiv"),
        ),
        SimpleNamespace(
            type="response.function_call_arguments.delta",
            item_id="gi1",
            delta='{"query":"LoRA"}',
        ),
        SimpleNamespace(
            type="response.function_call_arguments.delta",
            item_id="gi2",
            delta='{"query":"QLoRA"}',
        ),
        SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(id="gr1", usage={"input_tokens": 50, "output_tokens": 10}),
        ),
    ]
    turn2 = [
        SimpleNamespace(type="response.output_text.delta", delta="LoRA reduces trainable params."),
        SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(id="gr2", usage={"input_tokens": 40, "output_tokens": 12}),
        ),
    ]

    recorded_calls: list[dict] = []

    async def _gen(chunks):
        for c in chunks:
            yield c

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()
    mock_openai.responses.create = MagicMock(
        side_effect=lambda **kw: (
            recorded_calls.append(kw),
            _gen([turn1, turn2][len(recorded_calls) - 1]),
        )[1]
    )

    agent = GraphAgent(graph_rag_service=mock_rag, openai_client=mock_openai)
    agent.search_academic_web_arxiv = AsyncMock(return_value={"status": "success", "papers": []})

    events = [
        ev
        async for ev in agent.stream_chat(
            user_id=uuid4(),
            message="So sánh LoRA",
            folder_id=uuid4(),
            db=MagicMock(),
            retry_directive="Hãy nêu rõ số tham số.",
        )
    ]

    mock_rag.query_graph.assert_awaited_once()
    assert mock_rag.query_graph.call_args.kwargs.get("synthesize") is False
    assert "instructions" not in recorded_calls[0]
    assert recorded_calls[0]["input"][0]["role"] == "developer"
    assert "Hãy nêu rõ số tham số." not in recorded_calls[0]["input"][0]["content"]
    assert "Hãy nêu rõ số tham số." in recorded_calls[0]["input"][-1]["content"]
    tc_events = [e for e in events if e["event"] == "tool_call"]
    assert {e["data"]["name"] for e in tc_events} == {"search_knowledge_graph", "search_arxiv"}
    assert {e["data"]["arguments"]["query"] for e in tc_events} == {"LoRA", "QLoRA"}


@pytest.mark.asyncio
async def test_graph_agent_sets_prompt_cache_key_on_real_async_openai():
    """On real AsyncOpenAI clients, GraphAgent sets prompt_cache_key scoped to folder_id."""
    import openai
    from api.agents.graph_agent import GraphAgent

    folder_id = uuid4()
    recorded_calls: list[dict] = []

    async def _gen():
        yield SimpleNamespace(type="response.output_text.delta", delta="Cached response.")
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(id="gr_cache", usage={"input_tokens": 20, "output_tokens": 5}),
        )

    class _FakeRealClient(openai.AsyncOpenAI):
        pass

    client = _FakeRealClient(api_key="sk-test-cache-key")
    client.responses = MagicMock()
    client.responses.create = MagicMock(
        side_effect=lambda **kw: (recorded_calls.append(kw), _gen())[1]
    )

    agent = GraphAgent(openai_client=client)
    events = [
        ev
        async for ev in agent.stream_chat(
            user_id=uuid4(),
            message="Summarize folder",
            folder_id=folder_id,
            db=MagicMock(),
        )
    ]

    assert any(e["event"] == "done" for e in events)
    assert recorded_calls[0]["prompt_cache_key"] == f"verischolar:graph:{folder_id}"
    assert "instructions" not in recorded_calls[0]


@pytest.mark.asyncio
async def test_stream_graph_chat_hydrates_db_history_and_sets_max_react_turns(
    async_client,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
):
    """stream_graph_chat hydrates last 12 GraphMessageModel turns when history is empty and passes max_react_turns=8."""
    from datetime import UTC, datetime, timedelta

    from api.db.models.graph_message import GraphMessageModel
    from api.db.models.session import ResearchSessionModel
    from api.services.auth_service import AuthService

    token = auth_headers["Authorization"].split(" ")[1]
    user_id = AuthService.decode_token(token)["sub"]
    from uuid import UUID

    uid = UUID(user_id)

    thread = ResearchSessionModel(
        id=uuid4(),
        user_id=uid,
        workspace_type="graph",
        title="Hydration Thread",
    )
    db_session.add(thread)
    await db_session.flush()

    base_t = datetime.now(UTC) - timedelta(minutes=20)
    # Seed 14 user/assistant messages + 1 tool message (only last 12 user/assistant should be hydrated)
    for i in range(14):
        db_session.add(
            GraphMessageModel(
                id=uuid4(),
                user_id=uid,
                thread_id=thread.id,
                role="user" if i % 2 == 0 else "assistant",
                content=f"msg_{i}",
                created_at=base_t + timedelta(seconds=i * 10),
            )
        )
    db_session.add(
        GraphMessageModel(
            id=uuid4(),
            user_id=uid,
            thread_id=thread.id,
            role="tool",
            content="tool_noise",
            created_at=base_t + timedelta(seconds=200),
        )
    )
    await db_session.commit()

    captured_stream_kwargs: list[dict] = []
    captured_agent_turns: list[int] = []

    from api.agents.graph_agent import GraphAgent

    orig_init = GraphAgent.__init__

    def _spy_init(self, *args, **kwargs):
        orig_init(self, *args, **kwargs)
        captured_agent_turns.append(self.max_react_turns)

    async def _fake_stream_chat(self, *args, **kwargs):
        captured_stream_kwargs.append(kwargs)
        yield {"event": "delta", "data": {"content": "Follow-up answer."}}
        yield {"event": "done", "data": {"answer": "Follow-up answer.", "status": "completed"}}

    with (
        patch.object(GraphAgent, "__init__", _spy_init),
        patch.object(GraphAgent, "stream_chat", _fake_stream_chat),
    ):
        async with async_client.stream(
            "POST",
            "/api/v1/library/graph/chat:stream",
            headers=auth_headers,
            json={"message": "Current question", "thread_id": str(thread.id), "history": []},
        ) as resp:
            assert resp.status_code == 200
            async for _ in resp.aiter_text():
                pass

    assert captured_agent_turns == [8]
    assert len(captured_stream_kwargs) == 1
    hydrated = captured_stream_kwargs[0]["conversation_history"]
    assert len(hydrated) == 12
    assert [m["content"] for m in hydrated] == [f"msg_{i}" for i in range(2, 14)]
    assert all(m["role"] in ("user", "assistant") for m in hydrated)


@pytest.mark.asyncio
async def test_folder_refresh_community_summaries_rolls_back_on_error():
    """FolderService._refresh_community_summaries calls db.rollback() and suppresses errors on failure."""

    class _FakeSession:
        def __init__(self) -> None:
            self.commit = AsyncMock()
            self.rollback = AsyncMock()

    fake_db = _FakeSession()
    svc = FolderService(db=fake_db)  # type: ignore[arg-type]

    with patch(
        "api.services.graph_rag_service.GraphRAGService.refresh_folder_community_summary",
        new_callable=AsyncMock,
        side_effect=RuntimeError("simulated sql failure"),
    ):
        await svc._refresh_community_summaries(user_id=uuid4(), folder_ids=[uuid4(), None])

    fake_db.rollback.assert_awaited_once()
    fake_db.commit.assert_not_awaited()
