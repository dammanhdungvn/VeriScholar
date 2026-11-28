"""TDD tests for Task 6: Study Assistant Dual-Layer RAG Streaming Service & Thread Endpoints."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.note import ResearchNoteModel
from api.db.models.session import ResearchSessionModel
from api.db.models.study import StudyLessonModel, StudyMessageModel
from api.db.models.user import UserModel
from api.schemas.study import StudyChatStreamRequest, SynthesisConfigRequest
from api.services.auth_service import AuthService
from api.services.study_assistant_service import StudyAssistantService
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def _parse_sse_events(raw_chunks: list[str] | str) -> list[tuple[str, dict[str, Any]]]:
    """Parse raw SSE text into a list of (event_name, json_data) tuples."""
    text = "".join(raw_chunks) if isinstance(raw_chunks, list) else raw_chunks
    events: list[tuple[str, dict[str, Any]]] = []
    for block in text.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        if data_lines:
            payload = json.loads("\n".join(data_lines))
            events.append((event_name, payload))
    return events


async def _register_user_headers(
    async_client: AsyncClient, prefix: str = "study_rag"
) -> dict[str, str]:
    email = f"{prefix}.{uuid4().hex[:8]}@vnu.edu.vn"
    resp = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": f"Scholar {prefix.title()}",
        },
    )
    assert resp.status_code in (200, 201), resp.text
    body = resp.json()
    data = body.get("data", body)
    token = data.get("access_token") or data.get("tokens", {}).get("access_token", "")
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    """Resolve UserModel for the default authenticated test user."""
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user = await db_session.get(UserModel, UUID(claims["sub"]))
    assert user is not None
    return user


async def _make_mock_responses_client(
    *,
    reasoning_deltas: list[str] | None = None,
    output_deltas: list[str] | None = None,
    generated_title: str = "Attention Mechanism Study Guide",
) -> tuple[Any, list[dict[str, Any]]]:
    """Create a mock AsyncOpenAI client capturing Responses API kwargs."""
    captured_calls: list[dict[str, Any]] = []
    r_deltas = reasoning_deltas if reasoning_deltas is not None else ["Linking notes with chunks."]
    o_deltas = (
        output_deltas
        if output_deltas is not None
        else ["## Core Synthesis\n", "Scaled dot-product attention uses $1/\\sqrt{d_k}$ [1]."]
    )

    async def _fake_stream() -> AsyncIterator[Any]:
        for r in r_deltas:
            yield SimpleNamespace(type="response.reasoning_summary_text.delta", delta=r)
        for o in o_deltas:
            yield SimpleNamespace(type="response.output_text.delta", delta=o)

    async def _responses_create(**kwargs: Any) -> Any:
        captured_calls.append(kwargs)
        if kwargs.get("stream"):
            return _fake_stream()
        return SimpleNamespace(output_text=generated_title)

    client = SimpleNamespace(
        responses=SimpleNamespace(create=AsyncMock(side_effect=_responses_create))
    )
    return client, captured_calls


async def _seed_document_with_chunks(
    db_session: AsyncSession,
    user_id: UUID,
) -> tuple[DocumentModel, list[DocumentChunkModel]]:
    doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="attention_is_all_you_need.pdf",
        title="Attention Is All You Need",
        authors=["Ashish Vaswani", "Noam Shazeer"],
        publication_year=2017,
        content_hash=f"hash_{uuid4().hex[:12]}",
        file_size_bytes=8192,
        status="ready",
        is_persistent=True,
    )
    db_session.add(doc)
    await db_session.flush()

    chunks = [
        DocumentChunkModel(
            id=uuid4(),
            user_id=user_id,
            document_id=doc.id,
            chunk_index=0,
            page_number=3,
            content=(
                "Scaled Dot-Product Attention computes the dot products of the query with all "
                "keys, divides each by sqrt(d_k), and applies a softmax function to obtain weights."
            ),
            bounding_boxes=[[72.0, 120.0, 520.0, 180.0]],
            token_count=32,
        ),
        DocumentChunkModel(
            id=uuid4(),
            user_id=user_id,
            document_id=doc.id,
            chunk_index=1,
            page_number=4,
            content=(
                "Multi-head attention allows the model to jointly attend to information from "
                "different representation subspaces at different positions using h=8 parallel heads."
            ),
            bounding_boxes=[[72.0, 210.0, 520.0, 270.0]],
            token_count=28,
        ),
        DocumentChunkModel(
            id=uuid4(),
            user_id=user_id,
            document_id=doc.id,
            chunk_index=2,
            page_number=7,
            content=(
                "We trained our models on one machine with 8 NVIDIA P100 GPUs using Adam "
                "optimizer with warmup_steps=4000 and dropout P_drop=0.1."
            ),
            bounding_boxes=[[72.0, 310.0, 520.0, 360.0]],
            token_count=26,
        ),
    ]
    db_session.add_all(chunks)
    await db_session.commit()
    return doc, chunks


@pytest.mark.asyncio
async def test_study_assistant_dual_layer_rag_merges_notes_and_paper_chunks(
    db_session: AsyncSession,
    current_user: UserModel,
) -> None:
    """Layer 1 notes + Layer 2 DocumentChunkModel passages are merged, cited, persisted, and titled."""
    doc, chunks = await _seed_document_with_chunks(db_session, current_user.id)

    note_1 = ResearchNoteModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        chunk_id=chunks[0].id,
        selected_text="divides each by sqrt(d_k) to prevent vanishing softmax gradients",
        user_note="Crucial scaling factor for large d_k dimensions",
        page_number=3,
        bounding_boxes=[[72.0, 120.0, 520.0, 150.0]],
        tags=["attention", "scaling"],
        frozen_snapshot={"document_title": doc.title, "authors": doc.authors, "year": 2017},
        is_source_detached=False,
    )
    note_2 = ResearchNoteModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        chunk_id=chunks[1].id,
        selected_text="h=8 parallel attention heads project into distinct subspaces",
        user_note="Compare against single-head representational capacity",
        page_number=4,
        bounding_boxes=[[72.0, 210.0, 520.0, 240.0]],
        tags=["multi-head"],
        frozen_snapshot={"document_title": doc.title, "authors": doc.authors, "year": 2017},
        is_source_detached=False,
    )
    db_session.add_all([note_1, note_2])
    await db_session.commit()

    mock_client, captured_calls = await _make_mock_responses_client(
        generated_title="Scaled Multi-Head Attention Guide"
    )
    service = StudyAssistantService(db=db_session, openai_client=mock_client)
    thread = await service.create_thread(user_id=current_user.id)
    assert thread.title == "New Study Chat"

    req = StudyChatStreamRequest(
        message="Explain why scaled dot-product attention divides by sqrt(d_k) and how multi-head attention helps.",
        selected_note_ids=[str(note_1.id), str(note_2.id)],
    )

    raw_events = [
        chunk
        async for chunk in service.stream_message(
            user_id=current_user.id,
            thread_id=thread.id,
            payload=req,
        )
    ]
    parsed = _parse_sse_events(raw_events)
    event_names = [name for name, _ in parsed]

    assert "thinking" in event_names
    assert "citations" in event_names
    assert "token" in event_names
    assert "title" in event_names
    assert "done" in event_names
    assert "error" not in event_names

    # Verify Responses API call received BOTH Layer 1 verbatim notes AND Layer 2 document chunks
    stream_calls = [call for call in captured_calls if call.get("stream") is True]
    assert len(stream_calls) == 1
    stream_call = stream_calls[0]
    assert stream_call["model"] == "gpt-6-luna"

    serialized_input = json.dumps(stream_call["input"], ensure_ascii=False)
    # Layer 1 verbatim notes
    assert "divides each by sqrt(d_k) to prevent vanishing softmax gradients" in serialized_input
    assert "Crucial scaling factor for large d_k dimensions" in serialized_input
    assert "h=8 parallel attention heads project into distinct subspaces" in serialized_input
    # Layer 2 retrieved paper chunks
    assert "Scaled Dot-Product Attention computes the dot products" in serialized_input
    assert (
        "jointly attend to information from different representation subspaces" in serialized_input
    )

    # Verify citations SSE event contains [1] provenance with document_id, title, page, bboxes, snippet
    citations_payload = next(data for name, data in parsed if name == "citations")
    citations = citations_payload["citations"]
    assert len(citations) >= 1
    first_citation = citations[0]
    assert first_citation["index"] == 1
    assert first_citation["document_id"] == str(doc.id)
    assert first_citation["document_title"] == "Attention Is All You Need"
    assert first_citation["page_number"] in (3, 4, 7)
    assert isinstance(first_citation["bounding_boxes"], list)
    assert len(first_citation["bounding_boxes"]) >= 1
    assert first_citation["snippet"]

    # Verify user + assistant StudyMessageModel persisted
    msgs = (
        (
            await db_session.execute(
                select(StudyMessageModel)
                .where(StudyMessageModel.thread_id == thread.id)
                .order_by(StudyMessageModel.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    assert len(msgs) == 2
    assert msgs[0].role == "user"
    assert msgs[0].selected_note_ids == [str(note_1.id), str(note_2.id)]
    assert msgs[1].role == "assistant"
    assert "Scaled dot-product attention" in msgs[1].content
    assert msgs[1].reasoning_trace == "Linking notes with chunks."
    assert len(msgs[1].source_attributions) == len(citations)

    # Verify turn 1 auto-naming updated ResearchSessionModel.title and emitted title event
    title_payload = next(data for name, data in parsed if name == "title")
    assert title_payload["title"] == "Scaled Multi-Head Attention Guide"
    refreshed_thread = await db_session.get(ResearchSessionModel, thread.id)
    assert refreshed_thread is not None
    assert refreshed_thread.title == "Scaled Multi-Head Attention Guide"


@pytest.mark.asyncio
async def test_study_assistant_synthesis_config_injects_80_20_rubric(
    db_session: AsyncSession,
    current_user: UserModel,
) -> None:
    """Structured synthesis_config injects 80/20 rubric, deep_technical depth, Vietnamese, custom focus & reasoning."""
    doc, chunks = await _seed_document_with_chunks(db_session, current_user.id)
    note = ResearchNoteModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        chunk_id=chunks[0].id,
        selected_text="KV cache memory scales linearly with sequence length and head count.",
        user_note="Key decoding bottleneck in autoregressive Transformers",
        page_number=3,
        bounding_boxes=[[72.0, 120.0, 500.0, 145.0]],
        tags=["kv-cache"],
        frozen_snapshot={"document_title": doc.title},
        is_source_detached=False,
    )
    db_session.add(note)
    await db_session.commit()

    mock_client, captured_calls = await _make_mock_responses_client(
        output_deltas=["# Hướng dẫn 80/20 về KV Cache [1]"],
        generated_title="Hướng dẫn 80/20 KV Cache",
    )
    service = StudyAssistantService(db=db_session, openai_client=mock_client)
    thread = await service.create_thread(user_id=current_user.id)

    req = StudyChatStreamRequest(
        message="Tổng hợp bài học 80/20 cho ghi chú này.",
        selected_note_ids=[str(note.id)],
        synthesis_config=SynthesisConfigRequest(
            format_type="80_20_guide",
            depth="deep_technical",
            language="vi",
            custom_focus="KV cache",
        ),
        model="gpt-6.1-terra",
    )

    raw_events = [
        chunk
        async for chunk in service.stream_message(
            user_id=current_user.id,
            thread_id=thread.id,
            payload=req,
        )
    ]
    parsed = _parse_sse_events(raw_events)
    assert any(name == "done" for name, _ in parsed)

    stream_call = next(call for call in captured_calls if call.get("stream") is True)
    assert stream_call["model"] == "gpt-6.1-terra"
    assert "reasoning" in stream_call
    assert stream_call["reasoning"]["effort"] == "high"

    dev_content = stream_call["input"][0]["content"]
    assert "80/20" in dev_content
    assert "deep_technical" in dev_content.lower() or "deep technical" in dev_content.lower()
    assert "Vietnamese" in dev_content
    assert "KV cache" in dev_content

    # Verify synthesis_config persisted on assistant message
    msgs = (
        (
            await db_session.execute(
                select(StudyMessageModel).where(
                    StudyMessageModel.thread_id == thread.id, StudyMessageModel.role == "assistant"
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(msgs) == 1
    assert msgs[0].synthesis_config == {
        "format_type": "80_20_guide",
        "depth": "deep_technical",
        "language": "vi",
        "custom_focus": "KV cache",
    }


@pytest.mark.asyncio
async def test_study_assistant_handles_detached_notes_and_zero_notes_gracefully(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Detached note (document_id=None) and selected_note_ids=[] both succeed with 200 SSE done."""
    detached_note = ResearchNoteModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=None,
        chunk_id=None,
        selected_text="FlashAttention tiles Q, K, V blocks inside on-chip SRAM to avoid HBM I/O.",
        user_note="IO-aware exact attention insight from deleted PDF",
        page_number=2,
        bounding_boxes=[],
        tags=["flash-attention"],
        frozen_snapshot={
            "document_title": "FlashAttention: Fast and Memory-Efficient Exact Attention",
            "authors": ["Tri Dao"],
            "year": 2022,
        },
        is_source_detached=True,
    )
    db_session.add(detached_note)
    await db_session.commit()

    thread_resp = await async_client.post(
        "/api/v1/study/threads",
        headers=auth_headers,
        json={},
    )
    assert thread_resp.status_code == 201, thread_resp.text
    thread_id = thread_resp.json()["data"]["id"]

    mock_client, captured_calls = await _make_mock_responses_client(
        output_deltas=["FlashAttention keeps intermediate attention matrices in SRAM."],
        generated_title="FlashAttention SRAM Tiling",
    )

    with patch(
        "api.services.study_assistant_service.resolve_user_async_openai_client",
        new=AsyncMock(return_value=mock_client),
    ):
        # Case 1: Detached note (document_id=None, is_source_detached=True)
        resp_detached = await async_client.post(
            f"/api/v1/study/threads/{thread_id}/messages:stream",
            headers=auth_headers,
            json={
                "message": "Summarize my detached FlashAttention note.",
                "selected_note_ids": [str(detached_note.id)],
            },
        )
        assert resp_detached.status_code == 200, resp_detached.text
        assert "text/event-stream" in resp_detached.headers["content-type"]
        detached_events = _parse_sse_events(resp_detached.text)
        assert any(name == "done" for name, _ in detached_events)
        assert not any(name == "error" for name, _ in detached_events)

        stream_call_1 = next(c for c in captured_calls if c.get("stream") is True)
        serialized_1 = json.dumps(stream_call_1["input"], ensure_ascii=False)
        assert "FlashAttention: Fast and Memory-Efficient Exact Attention" in serialized_1
        assert "FlashAttention tiles Q, K, V blocks inside on-chip SRAM" in serialized_1

        # Case 2: Zero notes selected (selected_note_ids=[])
        resp_zero = await async_client.post(
            f"/api/v1/study/threads/{thread_id}/messages:stream",
            headers=auth_headers,
            json={
                "message": "What is the intuition behind rotary positional embeddings?",
                "selected_note_ids": [],
            },
        )
        assert resp_zero.status_code == 200, resp_zero.text
        assert "text/event-stream" in resp_zero.headers["content-type"]
        zero_events = _parse_sse_events(resp_zero.text)
        assert any(name == "done" for name, _ in zero_events)
        assert not any(name == "error" for name, _ in zero_events)


@pytest.mark.asyncio
async def test_study_assistant_lesson_revision_includes_active_lesson_markdown(
    db_session: AsyncSession,
    current_user: UserModel,
) -> None:
    """Passing active_lesson_id injects the lesson's markdown content into grounding context."""
    lesson = StudyLessonModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Transformer Attention Mastery",
        format_type="80_20_guide",
        markdown_content=(
            "# Transformer Attention Mastery\n\n"
            "## Section 1: Intuition\nAttention routes information dynamically.\n\n"
            "## Section 2: Variance Derivation\n"
            "If $q, k \\sim \\mathcal{N}(0, 1)$, then $\\text{Var}(q \\cdot k) = d_k$."
        ),
        source_note_ids=[],
        source_document_ids=[],
        source_attributions=[],
    )
    db_session.add(lesson)
    await db_session.commit()

    mock_client, captured_calls = await _make_mock_responses_client(
        output_deltas=["Here is a simpler intuition for Section 2..."],
        generated_title="Simplify Variance Derivation",
    )
    service = StudyAssistantService(db=db_session, openai_client=mock_client)
    thread = await service.create_thread(user_id=current_user.id)

    req = StudyChatStreamRequest(
        message="Simplify Section 2",
        selected_note_ids=[],
        active_lesson_id=lesson.id,
    )

    raw_events = [
        chunk
        async for chunk in service.stream_message(
            user_id=current_user.id,
            thread_id=thread.id,
            payload=req,
        )
    ]
    parsed = _parse_sse_events(raw_events)
    assert any(name == "done" for name, _ in parsed)

    stream_call = next(c for c in captured_calls if c.get("stream") is True)
    user_turn_text = stream_call["input"][-1]["content"]
    assert "Transformer Attention Mastery" in user_turn_text
    assert "## Section 2: Variance Derivation" in user_turn_text
    assert "\\text{Var}(q \\cdot k) = d_k" in user_turn_text


@pytest.mark.asyncio
async def test_study_thread_crud_and_cross_user_isolation(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """Full CRUD on /api/v1/study/threads with multi-tenant 404 isolation."""
    # Create thread with default title
    create_resp = await async_client.post(
        "/api/v1/study/threads",
        headers=auth_headers,
        json={},
    )
    assert create_resp.status_code == 201, create_resp.text
    thread = create_resp.json()["data"]
    thread_id = thread["id"]
    assert thread["title"] == "New Study Chat"
    assert thread["workspace_type"] == "notes"

    # List threads
    list_resp = await async_client.get("/api/v1/study/threads", headers=auth_headers)
    assert list_resp.status_code == 200
    assert any(item["id"] == thread_id for item in list_resp.json()["data"])

    # Rename thread
    patch_resp = await async_client.patch(
        f"/api/v1/study/threads/{thread_id}",
        headers=auth_headers,
        json={"title": "Attention Revision Chat"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["data"]["title"] == "Attention Revision Chat"

    # List messages (empty initially)
    msgs_resp = await async_client.get(
        f"/api/v1/study/threads/{thread_id}/messages",
        headers=auth_headers,
    )
    assert msgs_resp.status_code == 200
    assert msgs_resp.json()["data"] == []

    # Cross-user isolation: User B gets 404 on every thread operation
    user_b_headers = await _register_user_headers(async_client, prefix="study_b")
    assert (
        await async_client.get(
            f"/api/v1/study/threads/{thread_id}/messages", headers=user_b_headers
        )
    ).status_code == 404
    assert (
        await async_client.patch(
            f"/api/v1/study/threads/{thread_id}",
            headers=user_b_headers,
            json={"title": "Hijacked"},
        )
    ).status_code == 404
    assert (
        await async_client.post(
            f"/api/v1/study/threads/{thread_id}/messages:stream",
            headers=user_b_headers,
            json={"message": "Sneaky stream"},
        )
    ).status_code == 404
    assert (
        await async_client.delete(f"/api/v1/study/threads/{thread_id}", headers=user_b_headers)
    ).status_code == 404

    # Delete thread by owner
    del_resp = await async_client.delete(
        f"/api/v1/study/threads/{thread_id}",
        headers=auth_headers,
    )
    assert del_resp.status_code == 204

    # Subsequent messages fetch returns 404
    after_del = await async_client.get(
        f"/api/v1/study/threads/{thread_id}/messages",
        headers=auth_headers,
    )
    assert after_del.status_code == 404


@pytest.mark.asyncio
async def test_study_assistant_multi_paper_layer2_does_not_starve_later_papers(
    db_session: AsyncSession,
    current_user: UserModel,
) -> None:
    """Paper 2 and Paper 3 are not starved when Paper 1 has > 240 chunks and sorts first by UUID."""
    doc_ids = sorted([uuid4(), uuid4(), uuid4()])
    doc_1 = DocumentModel(
        id=doc_ids[0],
        user_id=current_user.id,
        filename="long_survey.pdf",
        title="Long Transformer Survey",
        authors=["Alice"],
        publication_year=2023,
        content_hash=f"hash_{uuid4().hex[:12]}",
        file_size_bytes=65536,
        status="ready",
        is_persistent=True,
    )
    doc_2 = DocumentModel(
        id=doc_ids[1],
        user_id=current_user.id,
        filename="speculative_decoding.pdf",
        title="Fast Inference via Speculative Decoding",
        authors=["Yaniv Leviathan"],
        publication_year=2023,
        content_hash=f"hash_{uuid4().hex[:12]}",
        file_size_bytes=8192,
        status="ready",
        is_persistent=True,
    )
    doc_3 = DocumentModel(
        id=doc_ids[2],
        user_id=current_user.id,
        filename="rope_scaling.pdf",
        title="RoPE Rotary Frequency Interpolation",
        authors=["Jianlin Su"],
        publication_year=2024,
        content_hash=f"hash_{uuid4().hex[:12]}",
        file_size_bytes=8192,
        status="ready",
        is_persistent=True,
    )
    db_session.add_all([doc_1, doc_2, doc_3])
    await db_session.flush()

    # Paper 1 has 260 chunks (> MAX_CANDIDATE_CHUNKS=240) and sorts first by document_id
    paper1_chunks = [
        DocumentChunkModel(
            id=uuid4(),
            user_id=current_user.id,
            document_id=doc_1.id,
            chunk_index=i,
            page_number=(i // 4) + 1,
            content=f"Background survey paragraph {i} covering general neural architectures.",
            bounding_boxes=[[72.0, 100.0, 500.0, 140.0]],
            token_count=12,
        )
        for i in range(260)
    ]
    paper2_chunk = DocumentChunkModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_2.id,
        chunk_index=0,
        page_number=2,
        content=(
            "Speculative Decoding drafts K tokens with a small model and verifies them in "
            "parallel using rejection sampling to guarantee identical target distribution."
        ),
        bounding_boxes=[[72.0, 150.0, 520.0, 200.0]],
        token_count=26,
    )
    paper3_chunk = DocumentChunkModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_3.id,
        chunk_index=0,
        page_number=5,
        content=(
            "RoPE rotary frequency interpolation rescales positional angles to extend context "
            "windows cleanly beyond pretraining length."
        ),
        bounding_boxes=[[72.0, 220.0, 520.0, 270.0]],
        token_count=22,
    )
    db_session.add_all([*paper1_chunks, paper2_chunk, paper3_chunk])

    notes = [
        ResearchNoteModel(
            id=uuid4(),
            user_id=current_user.id,
            document_id=doc_1.id,
            selected_text="Survey overview of Transformer efficiency",
            user_note="Baseline taxonomy",
            page_number=1,
            bounding_boxes=[],
            tags=["survey"],
            frozen_snapshot={"document_title": doc_1.title},
            is_source_detached=False,
        ),
        ResearchNoteModel(
            id=uuid4(),
            user_id=current_user.id,
            document_id=doc_2.id,
            selected_text="Rejection sampling verifies drafted tokens losslessly",
            user_note="Compare latency speedups",
            page_number=2,
            bounding_boxes=[],
            tags=["decoding"],
            frozen_snapshot={"document_title": doc_2.title},
            is_source_detached=False,
        ),
        ResearchNoteModel(
            id=uuid4(),
            user_id=current_user.id,
            document_id=doc_3.id,
            selected_text="Frequency interpolation extends RoPE context length",
            user_note="Long-context scaling",
            page_number=5,
            bounding_boxes=[],
            tags=["rope"],
            frozen_snapshot={"document_title": doc_3.title},
            is_source_detached=False,
        ),
    ]
    db_session.add_all(notes)
    await db_session.commit()

    service = StudyAssistantService(db=db_session)
    context = await service._retrieve_dual_layer_context(
        db=db_session,
        user_id=current_user.id,
        query="Compare Speculative Decoding rejection sampling and RoPE rotary frequency interpolation",
        selected_note_ids=[str(n.id) for n in notes],
    )

    cited_doc_ids = {attr["document_id"] for attr in context.source_attributions}
    assert str(doc_2.id) in cited_doc_ids
    assert str(doc_3.id) in cited_doc_ids


@pytest.mark.asyncio
async def test_study_assistant_stream_calls_db_rollback_on_exception(
    db_session: AsyncSession,
    current_user: UserModel,
) -> None:
    """When streaming raises an exception, db.rollback() is called and error SSE frame is emitted."""
    failing_client = SimpleNamespace(
        responses=SimpleNamespace(
            create=AsyncMock(side_effect=RuntimeError("Upstream Responses API failure"))
        )
    )
    service = StudyAssistantService(db=db_session, openai_client=failing_client)
    thread = await service.create_thread(user_id=current_user.id)

    rollback_spy = AsyncMock(wraps=db_session.rollback)
    with patch.object(db_session, "rollback", rollback_spy):
        raw_events = [
            chunk
            async for chunk in service.stream_message(
                user_id=current_user.id,
                thread_id=thread.id,
                payload=StudyChatStreamRequest(message="Trigger failure path"),
            )
        ]

    parsed = _parse_sse_events(raw_events)
    error_events = [data for name, data in parsed if name == "error"]
    assert len(error_events) == 1
    assert error_events[0]["code"] == "STUDY_STREAM_FAILED"
    assert rollback_spy.await_count == 1


def test_get_study_assistant_service_wires_embedding_service() -> None:
    """FastAPI dependency wires embedding_service into StudyAssistantService."""
    from api.v1.endpoints.study import get_study_assistant_service

    fake_db = SimpleNamespace()
    fake_embedding = SimpleNamespace(get_embedding=AsyncMock())
    svc = get_study_assistant_service(db=fake_db, embedding_service=fake_embedding)  # type: ignore[arg-type]
    assert svc.db is fake_db
    assert svc.embedding_service is fake_embedding


@pytest.mark.asyncio
async def test_study_assistant_multi_note_synthesis_guarantees_per_document_coverage(
    db_session: AsyncSession,
    current_user: UserModel,
) -> None:
    """When 5 notes span 5 distinct papers, Layer 2 ensures every paper receives >= 1 passage."""
    docs: list[DocumentModel] = []
    notes: list[ResearchNoteModel] = []
    for idx in range(5):
        doc = DocumentModel(
            id=uuid4(),
            user_id=current_user.id,
            title=f"Paper {idx + 1}",
            filename=f"paper_{idx + 1}.pdf",
            status="ready",
            content_hash=f"hash_cov_{idx}_{uuid4().hex[:6]}",
            file_size_bytes=1024,
            is_persistent=True,
        )
        docs.append(doc)
        db_session.add(doc)
        await db_session.flush()
        # Paper 0 has many dense keyword matches; Paper 4 only has 1 subtle match
        for c_idx in range(3):
            content = (
                f"Transformer attention scaling memory tiling paging quantization paper {idx + 1} chunk {c_idx}"
                if idx == 0
                else f"Paper {idx + 1} distinct mechanism details chunk {c_idx}"
            )
            chunk = DocumentChunkModel(
                id=uuid4(),
                user_id=current_user.id,
                document_id=doc.id,
                chunk_index=c_idx,
                page_number=c_idx + 1,
                content=content,
                bounding_boxes=[],
                token_count=16,
            )
            db_session.add(chunk)
        note = ResearchNoteModel(
            id=uuid4(),
            user_id=current_user.id,
            document_id=doc.id,
            selected_text=f"Key excerpt from Paper {idx + 1}",
            user_note=f"Transformer attention scaling note {idx + 1}",
            page_number=1,
            bounding_boxes=[],
            tags=["synthesis"],
            frozen_snapshot={"document_title": doc.title},
            is_source_detached=False,
        )
        notes.append(note)
        db_session.add(note)
    await db_session.commit()

    service = StudyAssistantService(db=db_session)
    context = await service._retrieve_dual_layer_context(
        db=db_session,
        user_id=current_user.id,
        query="Synthesize Transformer attention scaling memory tiling paging quantization",
        selected_note_ids=[str(n.id) for n in notes],
    )
    covered_docs = {str(c["document_id"]) for c in context.chunks}
    assert len(covered_docs) == 5, f"Expected all 5 papers covered, got {len(covered_docs)}"
