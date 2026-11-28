"""Tests for Reading Sub-threads, Project Hierarchy, and Selection Translate API."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.note import ResearchNoteModel
from api.db.models.session import (
    ResearchSessionModel,
    SessionDocumentModel,
    SessionThreadModel,
    SessionTurnModel,
)
from api.schemas.session import (
    SessionHubProjectItem,
    SessionThreadCreateRequest,
    SessionThreadItem,
    SessionThreadUpdateRequest,
    SessionTranslateRequest,
    SessionTranslateResponse,
)
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def test_session_thread_and_hub_schemas_defined() -> None:
    """Verify required Task 3 Pydantic schemas and ORM fields are defined."""
    req_create = SessionThreadCreateRequest(title="Method Critique")
    assert req_create.title == "Method Critique"

    req_update = SessionThreadUpdateRequest(title="Updated Title")
    assert req_update.title == "Updated Title"

    now = datetime.now(UTC)
    t_item = SessionThreadItem(
        id=uuid4(),
        session_id=uuid4(),
        title="Main Discussion",
        turn_count=2,
        last_message_preview="What is self-attention?",
        created_at=now,
        updated_at=now,
    )
    hub_item = SessionHubProjectItem(
        id=t_item.session_id,
        workspace_type="reading",
        title="Transformer Project",
        paper_count=1,
        note_count=2,
        thread_count=1,
        is_archived=False,
        updated_at=now,
        threads=[t_item],
    )
    assert hub_item.thread_count == 1
    assert hub_item.threads[0].title == "Main Discussion"

    tr_req = SessionTranslateRequest(text="Self-attention mechanism.")
    assert tr_req.target_language == "Vietnamese"
    tr_resp = SessionTranslateResponse(
        translated_text="Cơ chế tự chú ý (Self-attention).",
        target_language="Vietnamese",
        model="gpt-6-luna",
    )
    assert tr_resp.model == "gpt-6-luna"
    assert SessionThreadModel.__tablename__ == "session_threads"
    assert "thread_id" in SessionTurnModel.__table__.c


@pytest.mark.asyncio
async def test_lazy_backfill_legacy_turns_into_main_discussion_thread(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Test 1: A reading session with legacy turns (thread_id=None) auto-backfills into 'Main Discussion'."""
    res_create = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Legacy Reading Project", "workspace_type": "reading"},
    )
    assert res_create.status_code == 201
    session_id = UUID(res_create.json()["data"]["id"])

    sess_row = await db_session.get(ResearchSessionModel, session_id)
    assert sess_row is not None
    user_id = sess_row.user_id

    # Insert 2 legacy turns with thread_id=None
    base_time = datetime.now(UTC) - timedelta(minutes=10)
    turn1 = SessionTurnModel(
        id=uuid4(),
        user_id=user_id,
        session_id=session_id,
        thread_id=None,
        question="What is Scaled Dot-Product Attention?",
        answer="It computes attention weights by dividing dot products by sqrt(d_k).",
        citations=[],
        created_at=base_time,
    )
    turn2 = SessionTurnModel(
        id=uuid4(),
        user_id=user_id,
        session_id=session_id,
        thread_id=None,
        question="Why scale by 1/sqrt(d_k)?",
        answer="To counteract large dot products pushing softmax into small-gradient regions.",
        citations=[],
        created_at=base_time + timedelta(minutes=1),
    )
    db_session.add_all([turn1, turn2])
    await db_session.commit()

    # Listing threads must lazily create default "New Chat" thread and bind both legacy turns to it
    res_threads = await async_client.get(
        f"/api/v1/sessions/{session_id}/threads",
        headers=auth_headers,
    )
    assert res_threads.status_code == 200
    threads = res_threads.json()["data"]
    assert len(threads) == 1
    main_thread = threads[0]
    assert main_thread["title"] == "New Chat"
    assert main_thread["turn_count"] == 2
    assert main_thread["last_message_preview"] is not None
    main_thread_id = UUID(main_thread["id"])

    # Verify DB turns now have thread_id == main_thread_id
    db_turns = (
        (
            await db_session.execute(
                select(SessionTurnModel).where(SessionTurnModel.session_id == session_id)
            )
        )
        .scalars()
        .all()
    )
    assert len(db_turns) == 2
    assert all(t.thread_id == main_thread_id for t in db_turns)


@pytest.mark.asyncio
async def test_create_switch_rename_and_delete_last_reading_thread_recovers_cleanly_on_next_chat(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Test 2 (Review Focus #4): Sub-threads isolate turns; deleting all threads recovers cleanly."""
    res_create = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Multi-Thread Reading Session", "workspace_type": "reading"},
    )
    assert res_create.status_code == 201
    session_id = UUID(res_create.json()["data"]["id"])

    # Initial threads call ensures 1 default thread
    res_init_threads = await async_client.get(
        f"/api/v1/sessions/{session_id}/threads",
        headers=auth_headers,
    )
    assert res_init_threads.status_code == 200
    init_threads = res_init_threads.json()["data"]
    assert len(init_threads) == 1
    thread_1_id = init_threads[0]["id"]

    # Send a chat message in thread 1
    res_chat_1 = await async_client.post(
        f"/api/v1/sessions/{session_id}/chat",
        headers=auth_headers,
        json={
            "question": "Explain the encoder stack in detail.",
            "thread_id": thread_1_id,
            "stream": True,
        },
    )
    assert res_chat_1.status_code == 200

    # Create a second sub-thread
    res_new_thread = await async_client.post(
        f"/api/v1/sessions/{session_id}/threads",
        headers=auth_headers,
        json={"title": "Ablation Discussion"},
    )
    assert res_new_thread.status_code == 201
    thread_2 = res_new_thread.json()["data"]
    thread_2_id = thread_2["id"]
    assert thread_2["title"] == "Ablation Discussion"
    assert thread_2["turn_count"] == 0

    # Verify thread 2 has 0 messages while thread 1 has 1 message
    res_msgs_t2 = await async_client.get(
        f"/api/v1/sessions/{session_id}/messages?thread_id={thread_2_id}",
        headers=auth_headers,
    )
    assert res_msgs_t2.status_code == 200
    assert len(res_msgs_t2.json()["data"]) == 0

    res_msgs_t1 = await async_client.get(
        f"/api/v1/sessions/{session_id}/messages?thread_id={thread_1_id}",
        headers=auth_headers,
    )
    assert res_msgs_t1.status_code == 200
    assert len(res_msgs_t1.json()["data"]) == 1

    # Rename thread 2
    res_rename = await async_client.patch(
        f"/api/v1/sessions/{session_id}/threads/{thread_2_id}",
        headers=auth_headers,
        json={"title": "Renamed Ablation Critique"},
    )
    assert res_rename.status_code == 200
    assert res_rename.json()["data"]["title"] == "Renamed Ablation Critique"

    # Delete both threads (including the last remaining thread!)
    res_del_1 = await async_client.delete(
        f"/api/v1/sessions/{session_id}/threads/{thread_1_id}",
        headers=auth_headers,
    )
    assert res_del_1.status_code == 204

    res_del_2 = await async_client.delete(
        f"/api/v1/sessions/{session_id}/threads/{thread_2_id}",
        headers=auth_headers,
    )
    assert res_del_2.status_code == 204

    # Review Focus #4: Sending a chat message or listing threads after deleting all threads
    # must recover cleanly without 404 or 500 FK errors!
    res_chat_after_delete = await async_client.post(
        f"/api/v1/sessions/{session_id}/chat",
        headers=auth_headers,
        json={
            "question": "Fresh question after all threads were deleted.",
            "stream": True,
        },
    )
    assert res_chat_after_delete.status_code == 200

    res_threads_recovered = await async_client.get(
        f"/api/v1/sessions/{session_id}/threads",
        headers=auth_headers,
    )
    assert res_threads_recovered.status_code == 200
    recovered_threads = res_threads_recovered.json()["data"]
    assert len(recovered_threads) == 1
    assert recovered_threads[0]["turn_count"] == 1


@pytest.mark.asyncio
async def test_list_sessions_top_level_only_excludes_graph_and_deduplicates_writing_projects(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """Test 3: GET /api/v1/sessions?top_level_only=true returns reading + deduplicated writing, 0 graph."""
    # Create 1 draft D1 and 1 folder F1
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Manuscript D1"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    res_folder = await async_client.post(
        "/api/v1/folders",
        headers=auth_headers,
        json={"name": "Folder F1"},
    )
    assert res_folder.status_code == 201
    folder_id = res_folder.json()["data"]["id"]

    # 2 reading sessions
    for idx in (1, 2):
        r = await async_client.post(
            "/api/v1/sessions",
            headers=auth_headers,
            json={"title": f"Reading Project {idx}", "workspace_type": "reading"},
        )
        assert r.status_code == 201

    # 3 writing chat sessions sharing draft_id=D1
    for idx in (1, 2, 3):
        w = await async_client.post(
            "/api/v1/sessions",
            headers=auth_headers,
            json={
                "title": f"Writing Sub-thread {idx}",
                "workspace_type": "writing",
                "draft_id": draft_id,
            },
        )
        assert w.status_code == 201

    # 4 graph chat sessions
    for idx in (1, 2, 3, 4):
        g = await async_client.post(
            "/api/v1/sessions",
            headers=auth_headers,
            json={
                "title": f"Graph Chat {idx}",
                "workspace_type": "graph",
                "folder_id": folder_id if idx % 2 == 0 else None,
            },
        )
        assert g.status_code == 201

    res_top = await async_client.get(
        "/api/v1/sessions?top_level_only=true",
        headers=auth_headers,
    )
    assert res_top.status_code == 200
    body = res_top.json()
    items = body["data"]
    assert body["meta"]["total"] == 3
    assert len(items) == 3

    reading_items = [i for i in items if i["workspace_type"] == "reading"]
    writing_items = [i for i in items if i["workspace_type"] == "writing"]
    graph_items = [i for i in items if i["workspace_type"] == "graph"]

    assert len(reading_items) == 2
    assert len(writing_items) == 1
    assert len(graph_items) == 0
    assert writing_items[0]["draft_id"] == draft_id
    assert writing_items[0]["thread_count"] == 3


@pytest.mark.asyncio
async def test_sessions_hub_returns_nested_threads_and_matches_inner_thread_search(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Test 4: GET /api/v1/sessions/hub?q=Method+Critique matches inner sub-thread and returns nested threads."""
    res_reading = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Attention Mechanisms Deep Dive", "workspace_type": "reading"},
    )
    assert res_reading.status_code == 201
    reading_id = UUID(res_reading.json()["data"]["id"])

    sess_row = await db_session.get(ResearchSessionModel, reading_id)
    assert sess_row is not None
    user_id = sess_row.user_id

    # Attach 1 document and 2 notes to verify paper_count and note_count
    doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="attention.pdf",
        title="Attention Is All You Need",
        file_size_bytes=4096,
        page_count=15,
        content_hash=f"hash_{uuid4().hex[:12]}",
        status="completed",
    )
    db_session.add(doc)
    await db_session.flush()
    db_session.add(SessionDocumentModel(session_id=reading_id, document_id=doc.id, display_order=0))
    db_session.add_all(
        [
            ResearchNoteModel(
                id=uuid4(),
                user_id=user_id,
                document_id=doc.id,
                selected_text="Scaled dot-product attention",
                page_number=4,
                user_note="Note 1",
            ),
            ResearchNoteModel(
                id=uuid4(),
                user_id=user_id,
                document_id=doc.id,
                selected_text="Multi-head projection",
                page_number=5,
                user_note="Note 2",
            ),
        ]
    )
    await db_session.commit()

    # Create child sub-thread "Method Critique" inside the reading project
    res_thread = await async_client.post(
        f"/api/v1/sessions/{reading_id}/threads",
        headers=auth_headers,
        json={"title": "Method Critique"},
    )
    assert res_thread.status_code == 201

    # Also create an unrelated reading project
    await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Unrelated Biology Paper", "workspace_type": "reading"},
    )

    # Search /sessions/hub for inner thread title "Method Critique"
    res_hub = await async_client.get(
        "/api/v1/sessions/hub?q=Method+Critique",
        headers=auth_headers,
    )
    assert res_hub.status_code == 200
    hub_data = res_hub.json()["data"]
    assert len(hub_data) == 1
    project = hub_data[0]
    assert project["id"] == str(reading_id)
    assert project["title"] == "Attention Mechanisms Deep Dive"
    assert project["paper_count"] == 1
    assert project["note_count"] == 2
    assert project["thread_count"] >= 1
    thread_titles = [t["title"] for t in project["threads"]]
    assert "Method Critique" in thread_titles


@pytest.mark.asyncio
async def test_translate_selection_endpoint_preserves_technical_terms(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """Test 5: POST /api/v1/sessions/{id}/translate translates selection and preserves technical terms."""
    res_reading = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Translation Test Session", "workspace_type": "reading"},
    )
    assert res_reading.status_code == 201
    session_id = res_reading.json()["data"]["id"]

    res_tr = await async_client.post(
        f"/api/v1/sessions/{session_id}/translate",
        headers=auth_headers,
        json={
            "text": "We propose the Transformer based on self-attention.",
            "target_language": "Vietnamese",
        },
    )
    assert res_tr.status_code == 200
    data = res_tr.json()["data"]
    assert data["target_language"] == "Vietnamese"
    assert data["model"] == "gpt-6-luna"
    assert len(data["translated_text"].strip()) > 0
    assert "Transformer" in data["translated_text"]
    assert "self-attention" in data["translated_text"].lower()


@pytest.mark.asyncio
async def test_translate_selection_uses_responses_api_and_honors_byok_and_mock_gate(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SessionService.translate_selection uses client.responses.create and honors BYOK / mock gate."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock, patch

    from api.core.config import settings
    from api.services.session_service import SessionService

    res_reading = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Translate Responses API Session", "workspace_type": "reading"},
    )
    assert res_reading.status_code == 201
    session_id = UUID(res_reading.json()["data"]["id"])
    sess_row = await db_session.get(ResearchSessionModel, session_id)
    assert sess_row is not None

    fake_client = MagicMock()
    fake_client.responses = MagicMock()
    fake_client.responses.create = AsyncMock(
        return_value=SimpleNamespace(
            output_text="Cơ chế tự chú ý (self-attention) chuẩn hóa trọng số.",
            usage={"input_tokens": 18, "output_tokens": 14, "total_tokens": 32},
        )
    )
    fake_client.chat = MagicMock()
    fake_client.chat.completions = MagicMock()
    fake_client.chat.completions.create = AsyncMock(
        side_effect=AssertionError("chat.completions.create must never be called")
    )

    svc = SessionService(db=db_session)
    req = SessionTranslateRequest(
        text="Self-attention normalizes weights.",
        target_language="Vietnamese",
    )

    # 1. Explicit client -> calls responses.create
    res = await svc.translate_selection(
        session_id=session_id,
        user_id=sess_row.user_id,
        payload=req,
        openai_client=fake_client,
    )
    assert res.translated_text == "Cơ chế tự chú ý (self-attention) chuẩn hóa trọng số."
    fake_client.responses.create.assert_awaited_once()
    fake_client.chat.completions.create.assert_not_awaited()
    assert fake_client.responses.create.call_args.kwargs["model"] == "gpt-6-luna"

    # 2. BYOK key with LLM_PROVIDER=mock -> uses BYOK client via responses.create
    fake_client.responses.create.reset_mock()
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "mock")
    with (
        patch(
            "api.repositories.user_api_key_repository.UserApiKeyRepository.get_decrypted_key",
            new=AsyncMock(return_value="sk-byok-translate-key"),
        ),
        patch(
            "api.services.openai_client_factory.create_async_openai_client",
            return_value=fake_client,
        ) as mock_factory,
    ):
        res_byok = await svc.translate_selection(
            session_id=session_id,
            user_id=sess_row.user_id,
            payload=req,
        )
        assert res_byok.translated_text == "Cơ chế tự chú ý (self-attention) chuẩn hóa trọng số."
        mock_factory.assert_called_once()
        assert mock_factory.call_args.kwargs["api_key"] == "sk-byok-translate-key"
        fake_client.responses.create.assert_awaited_once()

    # 3. No BYOK key + LLM_PROVIDER=mock -> deterministic fallback without OpenAI call
    fake_client.responses.create.reset_mock()
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
    with (
        patch(
            "api.repositories.user_api_key_repository.UserApiKeyRepository.get_decrypted_key",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "api.services.openai_client_factory.create_async_openai_client",
            return_value=fake_client,
        ) as mock_factory_none,
    ):
        res_mock = await svc.translate_selection(
            session_id=session_id,
            user_id=sess_row.user_id,
            payload=req,
        )
        mock_factory_none.assert_not_called()
        fake_client.responses.create.assert_not_awaited()
        assert "self-attention" in res_mock.translated_text.lower()


@pytest.mark.asyncio
async def test_get_messages_without_thread_id_scopes_to_active_reading_thread(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """GET /sessions/{id}/messages with no thread_id on a reading session does not mix turns across sub-threads."""
    res_create = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Scoped Initial Load Project", "workspace_type": "reading"},
    )
    assert res_create.status_code == 201
    session_id = res_create.json()["data"]["id"]

    res_threads = await async_client.get(
        f"/api/v1/sessions/{session_id}/threads",
        headers=auth_headers,
    )
    assert res_threads.status_code == 200
    thread_1_id = res_threads.json()["data"][0]["id"]

    res_chat_1 = await async_client.post(
        f"/api/v1/sessions/{session_id}/chat",
        headers=auth_headers,
        json={
            "question": "Thread One Question Only",
            "thread_id": thread_1_id,
            "stream": True,
        },
    )
    assert res_chat_1.status_code == 200

    res_t2 = await async_client.post(
        f"/api/v1/sessions/{session_id}/threads",
        headers=auth_headers,
        json={"title": "Second Active Thread"},
    )
    assert res_t2.status_code == 201
    thread_2_id = res_t2.json()["data"]["id"]

    res_chat_2 = await async_client.post(
        f"/api/v1/sessions/{session_id}/chat",
        headers=auth_headers,
        json={
            "question": "Thread Two Question Only",
            "thread_id": thread_2_id,
            "stream": True,
        },
    )
    assert res_chat_2.status_code == 200

    # Calling /messages without ?thread_id must return ONLY turns from the latest active thread (thread_2)
    res_unscoped = await async_client.get(
        f"/api/v1/sessions/{session_id}/messages",
        headers=auth_headers,
    )
    assert res_unscoped.status_code == 200
    questions = [m["question"] for m in res_unscoped.json()["data"]]
    assert questions == ["Thread Two Question Only"]
