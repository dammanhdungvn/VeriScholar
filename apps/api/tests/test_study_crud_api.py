"""TDD tests for Task 5: Study Studio DB Models, Idempotent Migration & CRUD API."""

from __future__ import annotations

import re
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.db.init_db import ensure_database_schema
from api.db.models.document import DocumentModel
from api.db.models.session import ResearchSessionModel
from api.db.models.study import (
    LessonFolderModel,
    PaperScratchpadModel,
    StudyLessonModel,
    StudyMessageModel,
)
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
from httpx import AsyncClient
from sqlalchemy import CheckConstraint, select
from sqlalchemy.ext.asyncio import AsyncSession


async def _register_user_headers(
    async_client: AsyncClient, prefix: str = "study"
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


async def _create_document(db_session: AsyncSession, user_id: UUID, title: str) -> DocumentModel:
    doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename=f"{uuid4().hex[:8]}.pdf",
        title=title,
        authors=["Ashish Vaswani"],
        publication_year=2017,
        content_hash=f"hash_{uuid4().hex[:12]}",
        file_size_bytes=4096,
        status="ready",
        is_persistent=True,
    )
    db_session.add(doc)
    await db_session.commit()
    return doc


@pytest.mark.asyncio
async def test_scratchpad_get_empty_then_put_updates_idempotently(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """GET returns empty content before first save; PUT upserts and subsequent GET returns it."""
    doc = await _create_document(db_session, current_user.id, "Attention Is All You Need")

    # 1. GET before any write returns empty content
    get_empty = await async_client.get(
        f"/api/v1/study/scratchpads/{doc.id}",
        headers=auth_headers,
    )
    assert get_empty.status_code == 200, get_empty.text
    empty_data = get_empty.json()["data"]
    assert empty_data["document_id"] == str(doc.id)
    assert empty_data["content"] == ""

    # 2. First PUT creates scratchpad
    first_markdown = "## Key Takeaways\n- Self-attention is $O(n^2 d)$."
    put_one = await async_client.put(
        f"/api/v1/study/scratchpads/{doc.id}",
        headers=auth_headers,
        json={"content": first_markdown},
    )
    assert put_one.status_code == 200, put_one.text
    first_data = put_one.json()["data"]
    assert first_data["content"] == first_markdown
    assert first_data["id"] is not None

    # 3. Second PUT updates idempotently (same scratchpad row)
    second_markdown = (
        "## Key Takeaways\n- Self-attention is $O(n^2 d)$.\n- Positional encoding added."
    )
    put_two = await async_client.put(
        f"/api/v1/study/scratchpads/{doc.id}",
        headers=auth_headers,
        json={"content": second_markdown},
    )
    assert put_two.status_code == 200, put_two.text
    second_data = put_two.json()["data"]
    assert second_data["id"] == first_data["id"]
    assert second_data["content"] == second_markdown

    # 4. Subsequent GET returns persisted content
    get_after = await async_client.get(
        f"/api/v1/study/scratchpads/{doc.id}",
        headers=auth_headers,
    )
    assert get_after.status_code == 200, get_after.text
    assert get_after.json()["data"]["content"] == second_markdown

    # Verify only 1 row exists in paper_scratchpads
    rows = (
        (
            await db_session.execute(
                select(PaperScratchpadModel).where(
                    PaperScratchpadModel.user_id == current_user.id,
                    PaperScratchpadModel.document_id == doc.id,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_lesson_folder_and_lesson_full_crud(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Full CRUD lifecycle for lesson folders and study lessons with filtering and updates."""
    doc = await _create_document(db_session, current_user.id, "Attention Is All You Need")
    note_id_1 = str(uuid4())
    note_id_2 = str(uuid4())

    # 1. Create folder "Transformers"
    folder_resp = await async_client.post(
        "/api/v1/study/folders",
        headers=auth_headers,
        json={"name": "Transformers", "display_order": 1},
    )
    assert folder_resp.status_code == 201, folder_resp.text
    folder = folder_resp.json()["data"]
    folder_id = folder["id"]
    assert folder["name"] == "Transformers"
    assert folder["display_order"] == 1

    # Duplicate folder name for same user returns 409
    dup_resp = await async_client.post(
        "/api/v1/study/folders",
        headers=auth_headers,
        json={"name": "Transformers"},
    )
    assert dup_resp.status_code == 409

    # Create second folder for moving later
    folder2_resp = await async_client.post(
        "/api/v1/study/folders",
        headers=auth_headers,
        json={"name": "RAG Systems", "display_order": 2},
    )
    assert folder2_resp.status_code == 201
    folder2_id = folder2_resp.json()["data"]["id"]

    # List folders
    list_folders_resp = await async_client.get("/api/v1/study/folders", headers=auth_headers)
    assert list_folders_resp.status_code == 200
    assert [f["name"] for f in list_folders_resp.json()["data"]] == [
        "Transformers",
        "RAG Systems",
    ]

    # Rename folder
    patch_folder_resp = await async_client.patch(
        f"/api/v1/study/folders/{folder_id}",
        headers=auth_headers,
        json={"name": "Transformers & Attention", "display_order": 0},
    )
    assert patch_folder_resp.status_code == 200
    assert patch_folder_resp.json()["data"]["name"] == "Transformers & Attention"
    assert patch_folder_resp.json()["data"]["display_order"] == 0

    # 2. Create study lesson
    attributions = [
        {
            "index": 1,
            "document_id": str(doc.id),
            "document_title": doc.title,
            "page_number": 4,
            "snippet": "Scaled dot-product attention divides by sqrt(d_k).",
        }
    ]
    create_lesson_resp = await async_client.post(
        "/api/v1/study/lessons",
        headers=auth_headers,
        json={
            "title": "80/20 Guide: Scaled Dot-Product Attention",
            "folder_id": folder_id,
            "format_type": "80_20_guide",
            "markdown_content": "# Attention\nCore formula: $\\text{softmax}(QK^T / \\sqrt{d_k})V$ [1].",
            "source_note_ids": [note_id_1, note_id_2],
            "source_document_ids": [str(doc.id)],
            "source_attributions": attributions,
        },
    )
    assert create_lesson_resp.status_code == 201, create_lesson_resp.text
    lesson = create_lesson_resp.json()["data"]
    lesson_id = lesson["id"]
    assert lesson["title"] == "80/20 Guide: Scaled Dot-Product Attention"
    assert lesson["folder_id"] == folder_id
    assert lesson["format_type"] == "80_20_guide"
    assert lesson["source_note_ids"] == [note_id_1, note_id_2]
    assert lesson["source_document_ids"] == [str(doc.id)]
    assert lesson["source_attributions"] == attributions

    # Create a second lesson in folder2 to test filtering
    other_resp = await async_client.post(
        "/api/v1/study/lessons",
        headers=auth_headers,
        json={
            "title": "RAG Matrix",
            "folder_id": folder2_id,
            "format_type": "literature_matrix",
            "markdown_content": "| Paper | Metric |",
        },
    )
    assert other_resp.status_code == 201

    # 3. Filter lessons by folder_id, format_type, and q
    by_folder = await async_client.get(
        "/api/v1/study/lessons",
        params={"folder_id": folder_id},
        headers=auth_headers,
    )
    assert by_folder.status_code == 200
    assert [item["id"] for item in by_folder.json()["data"]] == [lesson_id]

    by_format = await async_client.get(
        "/api/v1/study/lessons",
        params={"format_type": "80_20_guide"},
        headers=auth_headers,
    )
    assert by_format.status_code == 200
    assert [item["id"] for item in by_format.json()["data"]] == [lesson_id]

    by_query = await async_client.get(
        "/api/v1/study/lessons",
        params={"q": "dot-product"},
        headers=auth_headers,
    )
    assert by_query.status_code == 200
    assert [item["id"] for item in by_query.json()["data"]] == [lesson_id]

    # 4. Get single lesson
    get_lesson = await async_client.get(
        f"/api/v1/study/lessons/{lesson_id}",
        headers=auth_headers,
    )
    assert get_lesson.status_code == 200
    assert get_lesson.json()["data"]["id"] == lesson_id

    # 5. Update title/markdown without clobbering folder_id
    patch_title = await async_client.patch(
        f"/api/v1/study/lessons/{lesson_id}",
        headers=auth_headers,
        json={
            "title": "80/20 Guide: Multi-Head Attention",
            "markdown_content": "# Multi-Head Attention\nUpdated synthesis.",
        },
    )
    assert patch_title.status_code == 200
    patched = patch_title.json()["data"]
    assert patched["title"] == "80/20 Guide: Multi-Head Attention"
    assert patched["markdown_content"] == "# Multi-Head Attention\nUpdated synthesis."
    assert patched["folder_id"] == folder_id

    # Move lesson to folder2, then to Uncategorized (folder_id=None)
    move_resp = await async_client.patch(
        f"/api/v1/study/lessons/{lesson_id}",
        headers=auth_headers,
        json={"folder_id": folder2_id},
    )
    assert move_resp.status_code == 200
    assert move_resp.json()["data"]["folder_id"] == folder2_id

    uncat_resp = await async_client.patch(
        f"/api/v1/study/lessons/{lesson_id}",
        headers=auth_headers,
        json={"folder_id": None},
    )
    assert uncat_resp.status_code == 200
    assert uncat_resp.json()["data"]["folder_id"] is None

    # 6. Delete lesson
    del_resp = await async_client.delete(
        f"/api/v1/study/lessons/{lesson_id}",
        headers=auth_headers,
    )
    assert del_resp.status_code == 204

    get_deleted = await async_client.get(
        f"/api/v1/study/lessons/{lesson_id}",
        headers=auth_headers,
    )
    assert get_deleted.status_code == 404


@pytest.mark.asyncio
async def test_deleting_lesson_folder_preserves_lessons_as_uncategorized(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """Deleting a LessonFolder MUST NOT delete contained lessons; sets folder_id = None."""
    folder_resp = await async_client.post(
        "/api/v1/study/folders",
        headers=auth_headers,
        json={"name": "Thesis Chapter 2"},
    )
    assert folder_resp.status_code == 201
    folder_id = folder_resp.json()["data"]["id"]

    lesson_resp = await async_client.post(
        "/api/v1/study/lessons",
        headers=auth_headers,
        json={
            "title": "FlashAttention Memory Hierarchy",
            "folder_id": folder_id,
            "format_type": "math_breakdown",
            "markdown_content": "## HBM vs SRAM tiling",
        },
    )
    assert lesson_resp.status_code == 201
    lesson_id = lesson_resp.json()["data"]["id"]
    assert lesson_resp.json()["data"]["folder_id"] == folder_id

    # Delete the folder
    del_folder = await async_client.delete(
        f"/api/v1/study/folders/{folder_id}",
        headers=auth_headers,
    )
    assert del_folder.status_code == 204

    # Lesson MUST still exist with folder_id = None
    get_lesson = await async_client.get(
        f"/api/v1/study/lessons/{lesson_id}",
        headers=auth_headers,
    )
    assert get_lesson.status_code == 200, get_lesson.text
    lesson_data = get_lesson.json()["data"]
    assert lesson_data["id"] == lesson_id
    assert lesson_data["folder_id"] is None
    assert lesson_data["title"] == "FlashAttention Memory Hierarchy"


@pytest.mark.asyncio
async def test_study_lesson_cross_user_isolation_returns_404(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """User B cannot read, update, or delete User A's folder, lesson, or scratchpad."""
    doc_a = await _create_document(db_session, current_user.id, "User A Private Paper")
    await async_client.put(
        f"/api/v1/study/scratchpads/{doc_a.id}",
        headers=auth_headers,
        json={"content": "Private scratchpad"},
    )

    folder_resp = await async_client.post(
        "/api/v1/study/folders",
        headers=auth_headers,
        json={"name": "Private Folder"},
    )
    assert folder_resp.status_code == 201
    folder_id = folder_resp.json()["data"]["id"]

    lesson_resp = await async_client.post(
        "/api/v1/study/lessons",
        headers=auth_headers,
        json={
            "title": "Private Lesson",
            "folder_id": folder_id,
            "format_type": "active_recall",
            "markdown_content": "Secret Q&A",
        },
    )
    assert lesson_resp.status_code == 201
    lesson_id = lesson_resp.json()["data"]["id"]

    # Register User B
    user_b_headers = await _register_user_headers(async_client, prefix="userb")

    # User B cannot access User A's scratchpad
    assert (
        await async_client.get(f"/api/v1/study/scratchpads/{doc_a.id}", headers=user_b_headers)
    ).status_code == 404
    assert (
        await async_client.put(
            f"/api/v1/study/scratchpads/{doc_a.id}",
            headers=user_b_headers,
            json={"content": "Hijack"},
        )
    ).status_code == 404

    # User B cannot update or delete User A's folder, nor create a lesson inside it
    assert (
        await async_client.patch(
            f"/api/v1/study/folders/{folder_id}",
            headers=user_b_headers,
            json={"name": "Hijacked"},
        )
    ).status_code == 404
    assert (
        await async_client.delete(f"/api/v1/study/folders/{folder_id}", headers=user_b_headers)
    ).status_code == 404
    assert (
        await async_client.post(
            "/api/v1/study/lessons",
            headers=user_b_headers,
            json={"title": "Sneaky", "folder_id": folder_id},
        )
    ).status_code == 404

    # User B cannot read, update, or delete User A's lesson
    assert (
        await async_client.get(f"/api/v1/study/lessons/{lesson_id}", headers=user_b_headers)
    ).status_code == 404
    assert (
        await async_client.patch(
            f"/api/v1/study/lessons/{lesson_id}",
            headers=user_b_headers,
            json={"title": "Hacked"},
        )
    ).status_code == 404
    assert (
        await async_client.delete(f"/api/v1/study/lessons/{lesson_id}", headers=user_b_headers)
    ).status_code == 404


@pytest.mark.asyncio
async def test_study_models_notes_workspace_and_idempotent_postgres_ddl(
    db_session: AsyncSession,
    current_user: UserModel,
) -> None:
    """Verify StudyMessageModel + workspace_type='notes' persistence and PostgreSQL idempotent DDL."""
    # 1. ORM constraint check on ResearchSessionModel
    checks = {
        c.name: c
        for c in ResearchSessionModel.__table__.constraints
        if isinstance(c, CheckConstraint)
    }
    assert "ck_research_sessions_workspace_type" in checks
    ws_sql = str(checks["ck_research_sessions_workspace_type"].sqltext)
    for ws in ("reading", "writing", "graph", "notes"):
        assert ws in ws_sql

    # 2. Persist a workspace_type='notes' thread and StudyMessageModel
    thread = ResearchSessionModel(
        id=uuid4(),
        user_id=current_user.id,
        title="New Study Chat",
        workspace_type="notes",
    )
    db_session.add(thread)
    await db_session.flush()

    msg = StudyMessageModel(
        user_id=current_user.id,
        thread_id=thread.id,
        role="assistant",
        content="Synthesized answer [1].",
        reasoning_trace="Analyzed 2 notes.",
        selected_note_ids=[str(uuid4())],
        synthesis_config={"format_type": "80_20_guide", "depth": "balanced"},
        source_attributions=[{"index": 1, "page_number": 3}],
        follow_up_suggestions=["Compare complexity"],
    )
    db_session.add(msg)
    await db_session.commit()

    fetched = await db_session.get(StudyMessageModel, msg.id)
    assert fetched is not None
    assert fetched.role == "assistant"
    assert fetched.synthesis_config == {"format_type": "80_20_guide", "depth": "balanced"}
    assert LessonFolderModel.__tablename__ == "lesson_folders"
    assert StudyLessonModel.__tablename__ == "study_lessons"

    # 3. Verify PostgreSQL idempotent DDL in ensure_database_schema
    executed_sql: list[str] = []

    async def _record_execute(statement, *_args, **_kwargs):
        executed_sql.append(str(statement))
        return MagicMock()

    mock_conn = MagicMock()
    mock_conn.dialect.name = "postgresql"
    mock_conn.execute = AsyncMock(side_effect=_record_execute)
    mock_conn.run_sync = AsyncMock()

    await ensure_database_schema(mock_conn)
    combined = re.sub(r"\s+", " ", "\n".join(executed_sql))

    assert "DROP CONSTRAINT IF EXISTS ck_research_sessions_workspace_type" in combined
    assert "'notes'" in combined
    for table_name in (
        "paper_scratchpads",
        "lesson_folders",
        "study_lessons",
        "study_messages",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {table_name}" in combined
    assert "idx_study_lessons_user_folder" in combined
    assert "idx_study_messages_thread_time" in combined
