"""TDD tests for Task 4: Unified Session/Thread Auto-Naming & Grounded Note Refine."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.graph_message import GraphMessageModel
from api.db.models.note import ResearchNoteModel
from api.db.models.session import (
    ResearchSessionModel,
    SessionThreadModel,
)
from api.db.models.user import UserModel
from api.schemas.note import AutoSeedNotesRequest, CreateNoteRequest, RefineNoteRequest
from api.schemas.session import SessionChatMessageRequest
from api.services.auth_service import AuthService
from api.services.graph_rag_service import GraphRAGService
from api.services.note_service import NoteService
from api.services.session_chat_service import SessionChatService
from api.services.session_service import SessionService
from api.services.thread_title_service import (
    DEFAULT_THREAD_TITLES,
    format_reading_session_title,
    generate_concise_thread_title,
    is_placeholder_thread_title,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    """Resolve UserModel for the authenticated test user."""
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user_id = UUID(claims["sub"])
    user = await db_session.get(UserModel, user_id)
    assert user is not None
    return user


def test_format_reading_session_title_single_and_multi() -> None:
    """Single paper -> exact title; 3 papers -> '{First} + 2 papers'; empty -> 'Untitled Reading'."""
    assert format_reading_session_title([]) == "Untitled Reading"
    assert format_reading_session_title(["   ", ""]) == "Untitled Reading"
    assert (
        format_reading_session_title(["Attention Is All You Need"]) == "Attention Is All You Need"
    )
    assert (
        format_reading_session_title(
            [
                "Attention Is All You Need",
                "BERT: Pre-training of Deep Bidirectional Transformers",
                "FlashAttention: Fast and Memory-Efficient Exact Attention",
            ]
        )
        == "Attention Is All You Need + 2 papers"
    )
    assert DEFAULT_THREAD_TITLES == {
        "reading_sub": "New Chat",
        "graph": "New Graph Chat",
        "notes": "New Study Chat",
    }
    assert is_placeholder_thread_title("New Chat") is True
    assert is_placeholder_thread_title("New Graph Chat") is True
    assert is_placeholder_thread_title("New Study Chat") is True
    assert is_placeholder_thread_title("Main Discussion") is True
    assert is_placeholder_thread_title("Scaled Dot-Product Attention") is False


@pytest.mark.asyncio
async def test_generate_concise_thread_title_uses_responses_api_and_falls_back() -> None:
    """Calls Responses API with max_output_tokens <= 32, strips quotes/periods, and falls back deterministically."""
    fake_client = MagicMock()
    fake_client.responses = MagicMock()
    fake_client.responses.create = AsyncMock(
        return_value=SimpleNamespace(output_text='  "Scaled Dot-Product Attention Scaling."  ')
    )
    fake_client.chat = MagicMock()
    fake_client.chat.completions = MagicMock()
    fake_client.chat.completions.create = AsyncMock(
        side_effect=AssertionError("chat.completions.create must never be called")
    )

    title = await generate_concise_thread_title(
        "Why divide dot products by sqrt(d_k) in attention?",
        "Dividing by sqrt(d_k) prevents large dot products from saturating softmax.",
        client=fake_client,
        model="gpt-6-luna",
    )
    assert title == "Scaled Dot-Product Attention Scaling"
    fake_client.responses.create.assert_awaited_once()
    fake_client.chat.completions.create.assert_not_awaited()
    call_kwargs = fake_client.responses.create.call_args.kwargs
    assert call_kwargs["model"] == "gpt-6-luna"
    assert "max_output_tokens" in call_kwargs
    assert call_kwargs["max_output_tokens"] <= 32

    # Fallback on client exception
    failing_client = MagicMock()
    failing_client.responses = MagicMock()
    failing_client.responses.create = AsyncMock(side_effect=RuntimeError("API timeout"))

    fallback = await generate_concise_thread_title(
        "Explain how LoRA rank decomposition reduces trainable parameters in transformers",
        "LoRA injects low-rank matrices A and B.",
        client=failing_client,
    )
    assert fallback == "Explain how LoRA rank decomposition reduces"
    assert fallback != "Main Discussion"

    # Fallback when client is None
    none_fallback = await generate_concise_thread_title(
        "  Compare PPO and DPO alignment stability?  ",
        "",
        client=None,
    )
    assert none_fallback == "Compare PPO and DPO alignment stability"
    assert none_fallback != "Main Discussion"


@pytest.mark.asyncio
async def test_default_session_thread_title_is_new_chat_not_main_discussion(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """SessionThreadModel.title default is 'New Chat' and SessionService never creates 'Main Discussion'."""
    assert SessionThreadModel.title.default is not None
    assert SessionThreadModel.title.default.arg == "New Chat"

    svc = SessionService(db=db_session)
    session = await svc.create_session(
        user_id=current_user.id,
        title="Transformer Reading",
        workspace_type="reading",
    )

    default_thread = await svc.ensure_default_thread(session.id, current_user.id)
    assert default_thread.title == "New Chat"
    assert default_thread.title != "Main Discussion"

    created_thread = await svc.create_thread(session.id, current_user.id, title=None)
    assert created_thread.title == "New Chat"
    assert created_thread.title != "Main Discussion"

    # Also check list_sessions_hub lazy thread creation on a brand-new reading session
    session2 = await svc.create_session(
        user_id=current_user.id,
        title="Hub Backfill Reading",
        workspace_type="reading",
    )
    hub_items, _ = await svc.list_sessions_hub(user_id=current_user.id, workspace_type="reading")
    hub_by_id = {item.id: item for item in hub_items}
    assert session2.id in hub_by_id
    assert len(hub_by_id[session2.id].threads) == 1
    assert hub_by_id[session2.id].threads[0].title == "New Chat"
    assert hub_by_id[session2.id].threads[0].title != "Main Discussion"


@pytest.mark.asyncio
async def test_add_document_updates_generic_reading_session_title_and_preserves_custom_title(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Attaching docs updates generic Reading session titles to paper title format, but keeps custom titles."""
    doc1 = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="attention.pdf",
        title="Attention Is All You Need",
        content_hash=f"h_{uuid4().hex[:10]}",
        file_size_bytes=2048,
        status="completed",
        is_persistent=True,
    )
    doc2 = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="bert.pdf",
        title="BERT: Pre-training of Deep Bidirectional Transformers",
        content_hash=f"h_{uuid4().hex[:10]}",
        file_size_bytes=2048,
        status="completed",
        is_persistent=True,
    )
    db_session.add_all([doc1, doc2])
    await db_session.commit()

    svc = SessionService(db=db_session)

    # 1. Generic session ("New Reading Session") gets renamed when doc1 is added
    generic_sess = await svc.create_session(
        user_id=current_user.id,
        title="New Reading Session",
        workspace_type="reading",
    )
    await svc.add_document_to_session(
        session_id=generic_sess.id,
        user_id=current_user.id,
        source_type="document_id",
        document_id=doc1.id,
    )
    refreshed = await db_session.get(ResearchSessionModel, generic_sess.id)
    assert refreshed is not None
    assert refreshed.title == "Attention Is All You Need"

    # 2. Session created with initial_document_ids and no title uses format_reading_session_title
    multi_sess = await svc.create_session(
        user_id=current_user.id,
        title=None,
        initial_document_ids=[doc1.id, doc2.id],
        workspace_type="reading",
    )
    assert multi_sess.title == "Attention Is All You Need + 1 papers"

    # 3. Custom-named session keeps its explicit title when adding a document
    custom_sess = await svc.create_session(
        user_id=current_user.id,
        title="My Custom Literature Review",
        workspace_type="reading",
    )
    await svc.add_document_to_session(
        session_id=custom_sess.id,
        user_id=current_user.id,
        source_type="document_id",
        document_id=doc1.id,
    )
    refreshed_custom = await db_session.get(ResearchSessionModel, custom_sess.id)
    assert refreshed_custom is not None
    assert refreshed_custom.title == "My Custom Literature Review"


@pytest.mark.asyncio
async def test_refine_note_prompt_grounds_in_both_draft_and_selected_excerpt(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """NoteService.refine_note grounds in BOTH draft note and Selected Paper Excerpt per Spec §3.5."""
    fake_client = MagicMock()
    fake_client.responses = MagicMock()
    fake_client.responses.create = AsyncMock(
        return_value=SimpleNamespace(
            output_text=(
                "**Core Idea:** Divide dot products $QK^T$ by $\\sqrt{d_k}$ before softmax.\n"
                "**Mechanism:** Large $d_k$ inflates dot-product variance, pushing softmax into "
                "saturation regions with tiny gradients.\n"
                "**Takeaway:** Scaling stabilizes gradient flow during training."
            ),
            usage={"input_tokens": 90, "output_tokens": 45, "total_tokens": 135},
        )
    )

    svc = NoteService(db=db_session)
    req = RefineNoteRequest(
        selected_text=(
            "We suspect that for large values of d_k, the dot products grow large in magnitude, "
            "pushing the softmax function into regions where it has extremely small gradients. "
            "To counteract this effect, we scale the dot products by 1/sqrt(d_k)."
        ),
        draft_note="scale by 1/sqrt dk so softmax doesnt saturate and kill gradients",
    )

    resp = await svc.refine_note(user_id=current_user.id, req=req, openai_client=fake_client)
    assert resp.model == "gpt-6-luna"
    assert "Core Idea" in resp.refined_note
    fake_client.responses.create.assert_awaited_once()

    call_kwargs = fake_client.responses.create.call_args.kwargs
    messages = call_kwargs["input"]
    dev_msg = next(m["content"] for m in messages if m["role"] == "developer")
    user_msg = next(m["content"] for m in messages if m["role"] == "user")

    dev_lower = dev_msg.lower()
    # Must explicitly ground in BOTH draft note and Selected Paper Excerpt
    assert "selected paper excerpt" in dev_lower
    assert "both" in dev_lower
    # Must permit restoring exact terminology / math symbols from the excerpt
    assert "symbol" in dev_lower or "terminology" in dev_lower
    # Must permit structured micro-bullets (Core Idea / Mechanism / Takeaway) for dense notes
    assert "core idea" in dev_lower
    assert "mechanism" in dev_lower
    assert "takeaway" in dev_lower
    # Must forbid external claims absent from BOTH draft and excerpt
    assert "absent from both" in dev_lower or "outside both" in dev_lower
    # User prompt includes both sections
    assert "Selected Paper Excerpt:" in user_msg
    assert "Researcher Draft Note:" in user_msg


@pytest.mark.asyncio
async def test_create_note_never_injects_auto_seeded_or_title_word_tags(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Creating a note with tags=[] persists tags=[] with zero auto-tag injection."""
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="attention.pdf",
        title="Attention Is All You Need",
        content_hash=f"h_{uuid4().hex[:10]}",
        file_size_bytes=4096,
        status="completed",
        is_persistent=True,
    )
    db_session.add(doc)
    await db_session.commit()

    svc = NoteService(db=db_session)
    created = await svc.create_note(
        user_id=current_user.id,
        req=CreateNoteRequest(
            document_id=doc.id,
            selected_text="Attention(Q, K, V) = softmax(QK^T / sqrt(d_k))V",
            page_number=4,
            user_note="Core scaled dot-product attention formula.",
            tags=[],
        ),
    )
    assert created.tags == []

    db_row = await db_session.get(ResearchNoteModel, created.id)
    assert db_row is not None
    assert db_row.tags == []


@pytest.mark.asyncio
async def test_auto_seed_notes_never_emits_auto_seeded_or_title_word_spam_tags(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Legacy auto_seed_notes never generates '#auto-seeded' or meaningless title-word tags like '#need'."""
    folder = FolderModel(id=uuid4(), user_id=current_user.id, name="LLM Systems")
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder.id,
        filename="attention.pdf",
        title="Attention Is All You Need",
        content_hash=f"h_{uuid4().hex[:10]}",
        file_size_bytes=4096,
        status="completed",
        is_persistent=True,
    )
    chunk = DocumentChunkModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        chunk_index=0,
        page_number=1,
        content=(
            "Abstract\n"
            "We propose a new simple network architecture, the Transformer, based solely on "
            "attention mechanisms, dispensing with recurrence and convolutions entirely."
        ),
        bounding_boxes=[[0.1, 0.1, 0.9, 0.3, 1]],
    )
    db_session.add(folder)
    await db_session.flush()
    db_session.add(doc)
    await db_session.flush()
    db_session.add(chunk)
    await db_session.commit()

    svc = NoteService(db=db_session)
    res = await svc.auto_seed_notes(
        user_id=current_user.id,
        req=AutoSeedNotesRequest(max_notes_per_paper=1, skip_papers_with_notes=True),
    )
    assert res.created_count == 1
    notes = list(
        (
            await db_session.execute(
                select(ResearchNoteModel).where(ResearchNoteModel.user_id == current_user.id)
            )
        )
        .scalars()
        .all()
    )
    assert len(notes) == 1
    assert "auto-seeded" not in notes[0].tags
    assert "need" not in notes[0].tags
    assert "attention" not in notes[0].tags


@pytest.mark.asyncio
async def test_session_chat_auto_names_placeholder_thread_on_turn_one_and_emits_in_done(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Turn 1 in a Reading sub-thread with placeholder title 'New Chat' auto-names it and emits thread_title."""
    session_svc = SessionService(db=db_session)
    session = await session_svc.create_session(
        user_id=current_user.id,
        title="Attention Is All You Need",
        workspace_type="reading",
    )
    thread = await session_svc.ensure_default_thread(session.id, current_user.id)
    assert thread.title == "New Chat"

    fake_client = MagicMock()
    fake_client.responses = MagicMock()
    fake_client.responses.create = AsyncMock(
        return_value=SimpleNamespace(output_text="Scaled Dot-Product Attention Math")
    )

    async def _never_disconnected() -> bool:
        return False

    chat_svc = SessionChatService(db=db_session, openai_client=fake_client)
    events: list[tuple[str, dict]] = []
    async for raw_chunk in chat_svc.stream_chat(
        session_id=session.id,
        user_id=current_user.id,
        request=SessionChatMessageRequest(
            question="Explain why attention divides by sqrt(d_k) in the Transformer",
            thread_id=thread.id,
            stream=True,
        ),
        is_disconnected=_never_disconnected,
    ):
        lines = raw_chunk.strip().splitlines()
        ev_line = next((ln for ln in lines if ln.startswith("event:")), "")
        data_line = next((ln for ln in lines if ln.startswith("data:")), "")
        if ev_line and data_line:
            ev_name = ev_line.split("event:", 1)[1].strip()
            raw_data = data_line.split("data:", 1)[1].strip()
            if raw_data and raw_data != "[DONE]":
                events.append((ev_name, json.loads(raw_data)))

    done_events = [payload for ev, payload in events if ev == "done"]
    assert len(done_events) == 1
    assert done_events[0].get("thread_title") == "Scaled Dot-Product Attention Math"

    refreshed_thread = await db_session.get(SessionThreadModel, thread.id)
    assert refreshed_thread is not None
    assert refreshed_thread.title == "Scaled Dot-Product Attention Math"


@pytest.mark.asyncio
async def test_graph_thread_auto_names_placeholder_thread_on_turn_one(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """GraphRAGService.maybe_autoname_graph_thread renames 'New Graph Chat' on turn 1 via Responses API."""
    graph_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=current_user.id,
        workspace_type="graph",
        title=DEFAULT_THREAD_TITLES["graph"],
    )
    db_session.add(graph_thread)
    await db_session.commit()

    fake_client = MagicMock()
    fake_client.responses = MagicMock()
    fake_client.responses.create = AsyncMock(
        return_value=SimpleNamespace(output_text="Transformer Citation Lineage")
    )

    graph_svc = GraphRAGService(openai_client=fake_client)
    updated_title = await graph_svc.maybe_autoname_graph_thread(
        db=db_session,
        thread=graph_thread,
        user_id=current_user.id,
        user_prompt="Trace how attention evolved from Bahdanau to FlashAttention",
        assistant_excerpt="Bahdanau introduced additive attention, followed by Vaswani et al.",
        is_first_turn=True,
    )
    assert updated_title == "Transformer Citation Lineage"

    refreshed = await db_session.get(ResearchSessionModel, graph_thread.id)
    assert refreshed is not None
    assert refreshed.title == "Transformer Citation Lineage"

    # Subsequent turn or already-named thread is NOT overwritten
    fake_client.responses.create.reset_mock()
    kept_title = await graph_svc.maybe_autoname_graph_thread(
        db=db_session,
        thread=refreshed,
        user_id=current_user.id,
        user_prompt="Now tell me about LoRA instead",
        assistant_excerpt="LoRA uses low-rank adapters.",
        is_first_turn=False,
    )
    assert kept_title == "Transformer Citation Lineage"
    fake_client.responses.create.assert_not_awaited()
    assert GraphMessageModel.__tablename__ == "graph_messages"


@pytest.mark.asyncio
async def test_create_graph_thread_defaults_to_new_graph_chat(
    async_client,
    auth_headers: dict[str, str],
) -> None:
    """POST /api/v1/library/graph/threads with no title defaults to 'New Graph Chat'."""
    resp = await async_client.post(
        "/api/v1/library/graph/threads",
        headers=auth_headers,
        json={},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["data"]["title"] == "New Graph Chat"
