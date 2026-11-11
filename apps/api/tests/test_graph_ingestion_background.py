"""Tests for Background Graph Extraction Ingestion on Document Upload and Star."""

import io
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
import pytest_asyncio
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user_id = claims["sub"]
    user = await db_session.get(UserModel, user_id)
    assert user is not None
    return user


@pytest.mark.asyncio
async def test_star_document_triggers_graph_extraction_background(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """POST /documents/{id}:star must set is_starred=True, starred_at not null, and queue background extraction."""
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="attention_paper.pdf",
        title="Attention Is All You Need",
        content_hash="hash_attention_star_bg_01",
        file_size_bytes=1024,
        status="ready",
        access_status="open_access_pdf",
        is_starred=False,
        is_persistent=False,
    )
    folder = FolderModel(
        id=uuid4(),
        user_id=current_user.id,
        name="AI Transformers",
        color="#3B82F6",
    )
    db_session.add_all([doc, folder])
    await db_session.commit()

    with patch(
        "api.v1.endpoints.documents.run_graph_extraction_background",
        new_callable=AsyncMock,
    ) as mock_bg:
        res = await async_client.post(
            f"/api/v1/documents/{doc.id}:star",
            headers=auth_headers,
            json={"folder_id": str(folder.id)},
        )
        assert res.status_code == 200, res.text
        assert mock_bg.called, "run_graph_extraction_background was not scheduled on :star"
        called_args = mock_bg.call_args.kwargs
        assert called_args["document_id"] == doc.id
        assert called_args["user_id"] == current_user.id

    await db_session.refresh(doc)
    assert doc.is_starred is True
    assert doc.is_persistent is True
    assert doc.starred_at is not None
    assert doc.folder_id == folder.id


@pytest.mark.asyncio
async def test_upload_document_triggers_graph_extraction_background(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
) -> None:
    """POST /documents/upload must accept background_tasks and queue run_graph_extraction_background."""
    pdf_content = (
        b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
    )
    files = {"file": ("test_upload_graph.pdf", io.BytesIO(pdf_content), "application/pdf")}

    with patch(
        "api.v1.endpoints.documents.run_graph_extraction_background",
        new_callable=AsyncMock,
    ) as mock_bg:
        res = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            files=files,
        )
        assert res.status_code == 202, res.text
        assert mock_bg.called, "run_graph_extraction_background was not scheduled on upload"
        called_args = mock_bg.call_args.kwargs
        assert "document_id" in called_args
        assert called_args["user_id"] == current_user.id


@pytest.mark.asyncio
async def test_toggle_star_document_sets_starred_at_and_triggers_background(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """POST /documents/{id}:toggle-star sets starred_at when starred and queues extraction."""
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="toggle_paper.pdf",
        title="Toggle Test Paper",
        content_hash="hash_toggle_test_01",
        file_size_bytes=1024,
        status="ready",
        access_status="open_access_pdf",
        is_starred=False,
        is_persistent=False,
    )
    db_session.add(doc)
    await db_session.commit()

    with patch(
        "api.v1.endpoints.documents.run_graph_extraction_background",
        new_callable=AsyncMock,
    ) as mock_bg:
        res = await async_client.post(
            f"/api/v1/documents/{doc.id}:toggle-star",
            headers=auth_headers,
            json={},
        )
        assert res.status_code == 200, res.text
        assert mock_bg.called

    await db_session.refresh(doc)
    assert doc.is_starred is True
    assert doc.starred_at is not None
