"""Tests for Deep Track 3 /writing upgrades: library evidence, compile assets, and GPT-6 /assist."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.agents.latex_coauthor_agent import LatexCoauthorAgent
from api.core.config import settings
from api.services.draft_service import DraftService
from api.services.graph_rag_service import GraphRAGService
from core.domain.entities.draft import DraftRole
from pydantic import SecretStr


@pytest.mark.asyncio
async def test_retrieve_writing_evidence_returns_chunks_without_llm_call(monkeypatch):
    """query_library_evidence path returns grounded excerpts + bibtex hints with zero LLM synthesis."""
    user_id = uuid4()
    doc_id = uuid4()
    chunk_id = uuid4()

    service = GraphRAGService()
    monkeypatch.setattr(
        service,
        "_call_openai_synthesis",
        AsyncMock(side_effect=AssertionError("Must not call LLM inside retrieve_writing_evidence")),
    )
    monkeypatch.setattr(
        service,
        "_execute_2_step_cte",
        AsyncMock(
            return_value={
                "nodes": [{"id": str(doc_id), "type": "Paper", "name": "FlashAttention"}],
                "edges": [],
                "evidence": [
                    {
                        "chunk_id": str(chunk_id),
                        "document_id": str(doc_id),
                        "page_number": 3,
                        "chunk_text": "FlashAttention uses tiling to reduce HBM accesses.",
                    }
                ],
            }
        ),
    )

    chunk_row = SimpleNamespace(
        id=chunk_id,
        document_id=doc_id,
        page_number=3,
        content="FlashAttention uses IO-aware tiling to avoid materializing the N x N matrix.",
        title="FlashAttention: Fast and Memory-Efficient Exact Attention",
        authors=["Tri Dao"],
        publication_year=2022,
    )
    mock_db = AsyncMock()
    exec_res = MagicMock()
    exec_res.all.return_value = [chunk_row]
    mock_db.execute = AsyncMock(return_value=exec_res)

    evidence = await service.retrieve_writing_evidence(
        db=mock_db,
        user_id=user_id,
        query="IO-aware tiling FlashAttention",
        top_k=5,
    )

    assert len(evidence) >= 1
    first = evidence[0]
    assert first["document_id"] == str(doc_id)
    assert first["page_number"] == 3
    assert "tiling" in first["excerpt"]
    assert "citation_key_hint" in first and first["citation_key_hint"]
    assert "bibtex_entry" in first and "@" in first["bibtex_entry"]


@pytest.mark.asyncio
async def test_compile_draft_merges_workspace_created_assets(tmp_path):
    """DraftService.compile_draft includes subfiles created inside workspace dir."""
    draft_id = uuid4()
    user_id = uuid4()
    draft = SimpleNamespace(
        id=draft_id,
        user_id=user_id,
        title="Paper",
        content=r"\documentclass{article}\begin{document}\input{sections/method}\end{document}",
        bib_content="",
        format="latex",
        version=1,
    )

    ws_manager = MagicMock()
    ws_manager.ensure_workspace = AsyncMock(return_value=tmp_path)
    ws_manager.collect_workspace_assets = MagicMock(
        return_value=[{"filename": "sections/method.tex", "content": "Method details"}]
    )

    clsi = MagicMock()
    clsi.compile = AsyncMock(return_value={"success": True, "pdf_path": None, "logs": "ok"})

    service = DraftService(db=AsyncMock(), clsi_compiler=clsi, workspace_manager=ws_manager)
    service.get_user_draft_role = AsyncMock(return_value=(draft, DraftRole.OWNER))
    service._load_draft_assets = AsyncMock(
        return_value=[{"filename": "figures/fig1.png", "content": b"pngbytes"}]
    )

    await service.compile_draft(user_id=user_id, draft_id=draft_id)

    clsi.compile.assert_awaited_once()
    passed_assets = clsi.compile.call_args.kwargs["assets"]
    filenames = {a["filename"] for a in passed_assets}
    assert filenames == {"figures/fig1.png", "sections/method.tex"}


@pytest.mark.asyncio
async def test_assist_draft_uses_gpt6_dispatch_params_and_no_hardcoded_vaswani(monkeypatch):
    """assist_draft resolves canonical GPT-6 model, strips temperature, and never fabricates vaswani."""
    monkeypatch.setattr(settings, "OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", SecretStr("sk-test-key"))

    captured_kwargs: list[dict] = []

    async def _mock_responses_create(**kwargs):
        captured_kwargs.append(kwargs)
        return SimpleNamespace(
            id="resp_assist_1",
            output_text="Rewritten text with \\cite{dao2022flashattention}.",
            usage={"input_tokens": 50, "output_tokens": 20, "total_tokens": 70},
        )

    mock_client = MagicMock()
    mock_client.responses = MagicMock()
    mock_client.responses.create = AsyncMock(side_effect=_mock_responses_create)

    draft = SimpleNamespace(
        id=uuid4(),
        user_id=uuid4(),
        content="Draft",
        bib_content="@article{dao2022flashattention, title={FlashAttention}, year={2022}}",
        version=1,
    )
    service = DraftService(db=AsyncMock(), openai_client=mock_client)
    service.get_user_draft_role = AsyncMock(return_value=(draft, DraftRole.OWNER))

    _orig, suggested, _expl, _conf, citations = await service.assist_draft(
        user_id=draft.user_id,
        draft_id=draft.id,
        action="polish",
        target_selection="Draft text",
    )

    assert len(captured_kwargs) == 1
    assert captured_kwargs[0]["model"] == "gpt-6-luna"
    assert "temperature" not in captured_kwargs[0]
    assert citations == ["dao2022flashattention"]
    assert "vaswani2017attention" not in citations

    # Offline fallback when client unavailable: must NOT fabricate vaswani2017attention
    offline_service = DraftService(db=AsyncMock(), openai_client=None)
    offline_service.get_user_draft_role = AsyncMock(return_value=(draft, DraftRole.OWNER))
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
    _o2, _s2, _e2, _c2, off_citations = await offline_service.assist_draft(
        user_id=draft.user_id,
        draft_id=draft.id,
        action="polish",
        target_selection="Draft text",
    )
    assert "vaswani2017attention" not in off_citations
    assert off_citations == ["dao2022flashattention"]

    # Empty bib_content offline fallback must also return [] rather than fabricating vaswani
    empty_bib_draft = SimpleNamespace(
        id=uuid4(),
        user_id=draft.user_id,
        content="Draft",
        bib_content="",
        version=1,
    )
    offline_service.get_user_draft_role = AsyncMock(return_value=(empty_bib_draft, DraftRole.OWNER))
    _o3, suggested_empty, _e3, _c3, empty_citations = await offline_service.assist_draft(
        user_id=draft.user_id,
        draft_id=empty_bib_draft.id,
        action="polish",
        target_selection="Draft text",
    )
    assert "vaswani2017attention" not in suggested_empty
    assert empty_citations == []


@pytest.mark.asyncio
async def test_latex_coauthor_agent_wires_retrieve_writing_evidence(tmp_path):
    """LatexCoauthorAgent._evidence_retriever prefers GraphRAGService.retrieve_writing_evidence."""
    draft_id = uuid4()
    user_id = uuid4()
    rag = GraphRAGService()
    rag.retrieve_writing_evidence = AsyncMock(
        return_value=[
            {
                "chunk_id": str(uuid4()),
                "document_id": str(uuid4()),
                "document_title": "FlashAttention",
                "page_number": 3,
                "citation_key_hint": "dao2022flashattention",
                "bibtex_entry": "@article{dao2022flashattention, title={FlashAttention}}",
                "excerpt": "IO-aware tiling",
                "score": 0.9,
            }
        ]
    )

    tc_ev = SimpleNamespace(
        type="function_call",
        id="fc_1",
        call_id="call_ev_1",
        name="query_library_evidence",
        arguments='{"query": "FlashAttention"}',
    )
    stream_turn1 = [
        SimpleNamespace(type="response.output_item.added", item=tc_ev),
        SimpleNamespace(type="response.completed", response=SimpleNamespace(id="r1", usage=None)),
    ]
    stream_turn2 = [
        SimpleNamespace(type="response.output_text.delta", delta="Grounded answer."),
        SimpleNamespace(type="response.completed", response=SimpleNamespace(id="r2", usage=None)),
    ]

    mock_client = MagicMock()
    mock_client.responses = MagicMock()
    mock_client.responses.create = AsyncMock(side_effect=[stream_turn1, stream_turn2])

    agent = LatexCoauthorAgent(graph_rag_service=rag, openai_client=mock_client)
    events = [
        ev
        async for ev in agent.run_stream(
            draft_id=draft_id,
            user_id=user_id,
            message="Cite FlashAttention",
            main_tex="\\documentclass{article}\\begin{document}Hi\\end{document}",
            db=AsyncMock(),
            workspace_dir=tmp_path,
        )
    ]

    rag.retrieve_writing_evidence.assert_awaited_once()
    assert any((e.get("type") or e.get("event")) == "done" for e in events)


@pytest.mark.asyncio
async def test_stream_chat_assist_passes_max_react_turns_12(monkeypatch, tmp_path):
    """DraftService.stream_chat_assist instantiates LatexCoauthorAgent with max_react_turns=12."""
    from unittest.mock import patch

    captured_turns: list[int] = []

    class _SpyAgent(LatexCoauthorAgent):
        def __init__(self, *args, **kwargs):
            captured_turns.append(kwargs.get("max_react_turns", -1))
            super().__init__(*args, **kwargs)

        async def run_stream(self, *args, **kwargs):
            yield {
                "type": "done",
                "event": "done",
                "data": {"final_answer": "ok", "main_tex": "tex", "bib_content": ""},
            }

    draft_id = uuid4()
    user_id = uuid4()
    draft = SimpleNamespace(
        id=draft_id,
        user_id=user_id,
        title="Paper",
        content="tex",
        bib_content="",
        version=1,
        previous_snapshot=None,
    )

    class _FakeTx:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    ws_manager = MagicMock()
    ws_manager.ensure_workspace = AsyncMock(return_value=tmp_path)
    mock_db = MagicMock()
    mock_db.refresh = AsyncMock()
    service = DraftService(db=mock_db, workspace_manager=ws_manager)
    service.get_user_draft_role = AsyncMock(return_value=(draft, DraftRole.OWNER))
    service._load_draft_assets = AsyncMock(return_value=[])
    service._transaction = MagicMock(return_value=_FakeTx())

    with patch("api.services.draft_service.LatexCoauthorAgent", _SpyAgent):
        events = [
            ev
            async for ev in service.stream_chat_assist(
                user_id=user_id,
                draft_id=draft_id,
                message="Help write section",
            )
        ]

    assert captured_turns == [12]
    assert any((e.get("type") or e.get("event")) == "done" for e in events)


@pytest.mark.asyncio
async def test_assist_draft_reused_chat_only_mock_does_not_mutate_responses(monkeypatch):
    """Reused MagicMock/AsyncMock configured only for chat.completions.create works across repeated calls."""
    monkeypatch.setattr(settings, "OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", SecretStr("sk-test-key"))

    draft = SimpleNamespace(
        id=uuid4(),
        user_id=uuid4(),
        content="Draft",
        bib_content="@article{dao2022flashattention, title={FlashAttention}, year={2022}}",
        version=1,
    )

    for mock_cls in (MagicMock, AsyncMock):
        mock_client = mock_cls()
        choice = SimpleNamespace(
            message=SimpleNamespace(content="Polished prose \\cite{dao2022flashattention}.")
        )
        mock_client.chat.completions.create = AsyncMock(
            return_value=SimpleNamespace(
                choices=[choice],
                usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            )
        )

        service = DraftService(db=MagicMock(), openai_client=mock_client)
        service.get_user_draft_role = AsyncMock(return_value=(draft, DraftRole.OWNER))

        for _ in range(2):
            _orig, suggested, _expl, _conf, citations = await service.assist_draft(
                user_id=draft.user_id,
                draft_id=draft.id,
                action="polish",
                target_selection="Draft text",
            )
            assert "Polished prose" in suggested
            assert citations == ["dao2022flashattention"]
            assert "responses" not in getattr(mock_client, "_mock_children", {})

        assert mock_client.chat.completions.create.await_count == 2


@pytest.mark.asyncio
async def test_retrieve_writing_evidence_unicode_tokens_and_empty_query_guard(monkeypatch):
    """Vietnamese Unicode queries preserve diacritics; empty/punctuation queries do not return unfiltered chunks."""
    user_id = uuid4()
    doc_id = uuid4()
    chunk_id = uuid4()

    service = GraphRAGService()
    monkeypatch.setattr(
        service,
        "_execute_2_step_cte",
        AsyncMock(return_value={"nodes": [], "edges": [], "evidence": []}),
    )

    vi_row = SimpleNamespace(
        id=chunk_id,
        document_id=doc_id,
        page_number=2,
        content="Phương pháp tối ưu hóa bộ nhớ GPU cho mô hình ngôn ngữ lớn.",
        title="Nghiên cứu tối ưu hóa suy luận",
        authors=["Nguyen An"],
        publication_year=2025,
    )
    mock_db = AsyncMock()
    exec_res = MagicMock()
    exec_res.all.return_value = [vi_row]
    mock_db.execute = AsyncMock(return_value=exec_res)

    # 1. Vietnamese query with diacritics must match and NOT treat tokens as empty
    vi_evidence = await service.retrieve_writing_evidence(
        db=mock_db,
        user_id=user_id,
        query="tối ưu hóa",
        top_k=5,
    )
    assert len(vi_evidence) == 1
    assert "tối ưu hóa" in vi_evidence[0]["excerpt"]
    assert vi_evidence[0]["score"] > 0.5
    assert mock_db.execute.await_count == 1

    # 2. Empty / punctuation-only query without embeddings must NOT run an unfiltered table scan
    mock_db.execute.reset_mock()
    empty_evidence = await service.retrieve_writing_evidence(
        db=mock_db,
        user_id=user_id,
        query="   ... !!!  ",
        top_k=5,
    )
    assert empty_evidence == []
    assert mock_db.execute.await_count == 0
