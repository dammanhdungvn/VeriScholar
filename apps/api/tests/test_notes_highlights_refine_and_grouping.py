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
