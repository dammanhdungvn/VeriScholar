"""Tests for Task 4: Backend Notes Upgrade (highlight_color, session_id, refine, grouping)."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.session import ResearchSessionModel, SessionDocumentModel
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    """Resolve UserModel for the current authenticated test user."""
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user_id = UUID(claims["sub"])
    user = await db_session.get(UserModel, user_id)
    assert user is not None
    return user


@pytest.mark.asyncio
async def test_create_and_update_note_with_highlight_color_and_session_id(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Creating a note with highlight_color='emerald' and session_id persists both,
    returns session_title and highlight_color='emerald' in GET /api/v1/notes?session_id=...,
    and PATCH /api/v1/notes/{id} updates highlight_color='rose'.
    """
    folder = FolderModel(
        id=uuid4(),
        user_id=current_user.id,
        name="LLMs",
    )
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder.id,
        filename="attention.pdf",
        title="Attention Is All You Need",
        authors=["Ashish Vaswani"],
        publication_year=2017,
        content_hash=f"hash_{uuid4().hex[:12]}",
        file_size_bytes=4096,
        status="ready",
        is_persistent=True,
    )
    reading_session = ResearchSessionModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Attention Mechanisms Project",
        workspace_type="reading",
        active_document_id=doc.id,
    )
    db_session.add_all([folder, doc, reading_session])
    await db_session.flush()
    db_session.add(
        SessionDocumentModel(
            session_id=reading_session.id,
            document_id=doc.id,
            display_order=0,
        )
    )
    await db_session.commit()

    create_resp = await async_client.post(
        "/api/v1/notes",
        headers=auth_headers,
        json={
            "document_id": str(doc.id),
            "session_id": str(reading_session.id),
            "selected_text": "Attention(Q, K, V) = softmax(QK^T / sqrt(d_k))V",
            "bounding_boxes": [[0.15, 0.22, 0.85, 0.30, 4]],
            "page_number": 4,
            "user_note": "Core attention equation",
            "tags": ["attention", "formula"],
            "highlight_color": "emerald",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    created_data = create_resp.json()["data"]
    note_id = created_data["id"]
    etag = create_resp.headers["ETag"]

    assert created_data["highlight_color"] == "emerald"
    assert created_data["session_id"] == str(reading_session.id)
    assert created_data["session_title"] == "Attention Mechanisms Project"
    assert created_data["folder_id"] == str(folder.id)
    assert created_data["folder_name"] == "LLMs"
    assert created_data["frozen_snapshot"]["highlight_color"] == "emerald"
    assert created_data["frozen_snapshot"]["session_id"] == str(reading_session.id)

    list_resp = await async_client.get(
        "/api/v1/notes",
        params={"session_id": str(reading_session.id), "per_page": 500},
        headers=auth_headers,
    )
    assert list_resp.status_code == 200, list_resp.text
    items = list_resp.json()["data"]
    assert len(items) == 1
    assert items[0]["id"] == note_id
    assert items[0]["highlight_color"] == "emerald"
    assert items[0]["session_id"] == str(reading_session.id)
    assert items[0]["session_title"] == "Attention Mechanisms Project"
    assert items[0]["folder_id"] == str(folder.id)
    assert items[0]["folder_name"] == "LLMs"

    patch_resp = await async_client.patch(
        f"/api/v1/notes/{note_id}",
        headers={**auth_headers, "If-Match": etag},
        json={"highlight_color": "rose"},
    )
    assert patch_resp.status_code == 200, patch_resp.text
    patched_data = patch_resp.json()["data"]
    assert patched_data["highlight_color"] == "rose"
    assert patched_data["session_id"] == str(reading_session.id)
    assert patched_data["version"] == 2


@pytest.mark.asyncio
async def test_list_notes_resolves_fallback_reading_session_for_legacy_notes(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """A note created with session_id=None whose document_id belongs to a non-archived
    reading session 'Transformer Deep Dive' is enriched with session_id and
    session_title='Transformer Deep Dive' in GET /api/v1/notes.
    """
    folder = FolderModel(
        id=uuid4(),
        user_id=current_user.id,
        name="AI Systems",
    )
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder.id,
        filename="transformer.pdf",
        title="Transformer Architecture Analysis",
        content_hash=f"hash_{uuid4().hex[:12]}",
        file_size_bytes=2048,
        status="ready",
        is_persistent=True,
    )
    archived_session = ResearchSessionModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Archived Old Session",
        workspace_type="reading",
        is_archived=True,
    )
    active_reading_session = ResearchSessionModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Transformer Deep Dive",
        workspace_type="reading",
        is_archived=False,
    )
    db_session.add_all([folder, doc, archived_session, active_reading_session])
    await db_session.flush()
    db_session.add_all(
        [
            SessionDocumentModel(
                session_id=archived_session.id,
                document_id=doc.id,
                display_order=0,
            ),
            SessionDocumentModel(
                session_id=active_reading_session.id,
                document_id=doc.id,
                display_order=0,
            ),
        ]
    )
    await db_session.commit()

    # Create legacy note with session_id=None (default highlight_color='amber')
    create_resp = await async_client.post(
        "/api/v1/notes",
        headers=auth_headers,
        json={
            "document_id": str(doc.id),
            "selected_text": (
                "Multi-head attention allows the model to jointly attend to information."
            ),
            "page_number": 5,
            "user_note": "Legacy note before session_id column",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    note_id = create_resp.json()["data"]["id"]

    list_resp = await async_client.get(
        "/api/v1/notes",
        headers=auth_headers,
    )
    assert list_resp.status_code == 200, list_resp.text
    items = list_resp.json()["data"]
    matching = [item for item in items if item["id"] == note_id]
    assert len(matching) == 1
    enriched = matching[0]
    assert enriched["highlight_color"] == "amber"
    assert enriched["session_id"] == str(active_reading_session.id)
    assert enriched["session_title"] == "Transformer Deep Dive"
    assert enriched["folder_id"] == str(folder.id)
    assert enriched["folder_name"] == "AI Systems"

    # Filtering by session_id also includes legacy notes via SessionDocumentModel
    filtered_resp = await async_client.get(
        "/api/v1/notes",
        params={"session_id": str(active_reading_session.id)},
        headers=auth_headers,
    )
    assert filtered_resp.status_code == 200, filtered_resp.text
    filtered_ids = [item["id"] for item in filtered_resp.json()["data"]]
    assert note_id in filtered_ids


@pytest.mark.asyncio
async def test_refine_note_endpoint_polishes_rough_user_note(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """POST /api/v1/notes:refine polishes rough user notes using gpt-6-luna."""
    refine_resp = await async_client.post(
        "/api/v1/notes:refine",
        headers=auth_headers,
        json={
            "selected_text": (
                "Scaled Dot-Product Attention: We compute the dot products of the query "
                "with all keys, divide each by sqrt(d_k), and apply a softmax function "
                "to obtain the weights on the values."
            ),
            "draft_note": "chia sqrt dk de tranh gradient nho khi dk lon",
        },
    )
    assert refine_resp.status_code == 200, refine_resp.text
    body = refine_resp.json()
    assert body["success"] is True
    data = body["data"]
    assert data["model"] == "gpt-6-luna"
    assert isinstance(data["refined_note"], str)
    assert len(data["refined_note"].strip()) > 0
    assert "gradient" in data["refined_note"].lower()


@pytest.mark.asyncio
async def test_refine_note_uses_responses_api_and_honors_byok_and_mock_gate(
    current_user: UserModel,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NoteService.refine_note uses client.responses.create (never chat.completions) and honors BYOK / mock gate."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock, patch

    from api.core.config import settings
    from api.schemas.note import RefineNoteRequest
    from api.services.note_service import NoteService

    fake_client = MagicMock()
    fake_client.responses = MagicMock()
    fake_client.responses.create = AsyncMock(
        return_value=SimpleNamespace(
            output_text="• Refined via Responses API: scale by 1/sqrt(d_k).",
            usage={"input_tokens": 20, "output_tokens": 12, "total_tokens": 32},
        )
    )
    fake_client.chat = MagicMock()
    fake_client.chat.completions = MagicMock()
    fake_client.chat.completions.create = AsyncMock(
        side_effect=AssertionError("chat.completions.create must never be called")
    )

    svc = NoteService(db=db_session)
    req = RefineNoteRequest(
        selected_text="Divide each dot product by sqrt(d_k).",
        draft_note="chia sqrt dk de tranh gradient nho",
    )

    # 1. Explicit client -> calls responses.create
    res = await svc.refine_note(user_id=current_user.id, req=req, openai_client=fake_client)
    assert res.refined_note == "• Refined via Responses API: scale by 1/sqrt(d_k)."
    fake_client.responses.create.assert_awaited_once()
    fake_client.chat.completions.create.assert_not_awaited()
    call_kwargs = fake_client.responses.create.call_args.kwargs
    assert call_kwargs["model"] == "gpt-6-luna"
    assert isinstance(call_kwargs["input"], list)

    # 2. BYOK key lookup with mock LLM enabled -> bypasses mock gate and creates pooled client
    fake_client.responses.create.reset_mock()
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "mock")
    with (
        patch(
            "api.repositories.user_api_key_repository.UserApiKeyRepository.get_decrypted_key",
            new=AsyncMock(return_value="sk-byok-user-note-key"),
        ),
        patch(
            "api.services.openai_client_factory.create_async_openai_client",
            return_value=fake_client,
        ) as mock_factory,
    ):
        res_byok = await svc.refine_note(user_id=current_user.id, req=req)
        assert res_byok.refined_note == "• Refined via Responses API: scale by 1/sqrt(d_k)."
        mock_factory.assert_called_once()
        assert mock_factory.call_args.kwargs["api_key"] == "sk-byok-user-note-key"
        fake_client.responses.create.assert_awaited_once()

    # 3. No BYOK key + LLM_PROVIDER=mock -> falls back deterministically without calling OpenAI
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
        res_mock = await svc.refine_note(user_id=current_user.id, req=req)
        mock_factory_none.assert_not_called()
        fake_client.responses.create.assert_not_awaited()
        assert "sqrt" in res_mock.refined_note.lower()
