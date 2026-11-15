"""Tests for Writing Workspace copy_entry, Multipart Upload (/workspace/upload),
and Thread Management Endpoints.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.db.models.draft import DraftModel
from api.db.models.draft_asset import DraftAssetModel
from api.db.models.draft_message import DraftMessageModel
from api.db.models.session import ResearchSessionModel
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
from api.services.draft_service import DraftService
from api.services.writing_workspace_manager import WritingWorkspaceManager
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user_id = UUID(claims["sub"])
    user = await db_session.get(UserModel, user_id)
    assert user is not None
    return user


@pytest.fixture
def workspace_tmp_dir(tmp_path: Path) -> Path:
    ws_dir = tmp_path / "test_workspaces"
    ws_dir.mkdir(parents=True, exist_ok=True)
    return ws_dir


@pytest.fixture
def workspace_manager(workspace_tmp_dir: Path) -> WritingWorkspaceManager:
    return WritingWorkspaceManager(base_dir=workspace_tmp_dir)


# ==============================================================================
# Unit Tests: WritingWorkspaceManager.copy_entry & write_uploaded_file
# ==============================================================================


@pytest.mark.asyncio
async def test_copy_entry_file_and_duplicate_suffix(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="Copy Entry Test Draft",
        content=r"\documentclass{article}\begin{document}Main\end{document}",
        bib_content="@article{test2026, title={Bib}}",
        version=1,
    )
    ws_dir = await workspace_manager.ensure_workspace(draft)

    workspace_manager.create_folder(draft_id, "chapters")
    workspace_manager.write_text_file(
        draft_id,
        "chapters/intro.tex",
        r"\section{Introduction}" + "\nContent of intro.",
    )

    # 1. Copy chapters/intro.tex -> chapters/intro.tex
    # Auto-generates chapters/intro copy.tex without overwriting
    copy1 = workspace_manager.copy_entry(draft_id, "chapters/intro.tex", "chapters/intro.tex")
    assert copy1["path"] == "chapters/intro copy.tex"
    assert copy1["name"] == "intro copy.tex"
    assert (ws_dir / "chapters" / "intro copy.tex").exists()
    assert (ws_dir / "chapters" / "intro.tex").exists()

    # 2. Copy chapters/intro.tex -> chapters/intro.tex again
    # Auto-generates chapters/intro copy 2.tex
    copy2 = workspace_manager.copy_entry(draft_id, "chapters/intro.tex", "chapters/intro.tex")
    assert copy2["path"] == "chapters/intro copy 2.tex"
    assert copy2["name"] == "intro copy 2.tex"
    assert (ws_dir / "chapters" / "intro copy 2.tex").exists()

    # 3. Copy chapters/intro.tex to a distinct new target path
    copy3 = workspace_manager.copy_entry(
        draft_id, "chapters/intro.tex", "chapters/intro_backup.tex"
    )
    assert copy3["path"] == "chapters/intro_backup.tex"
    assert (ws_dir / "chapters" / "intro_backup.tex").exists()


@pytest.mark.asyncio
async def test_copy_entry_directory_and_descendant_guard(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="Directory Copy Guard Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    ws_dir = await workspace_manager.ensure_workspace(draft)

    workspace_manager.create_folder(draft_id, "chapters")
    workspace_manager.write_text_file(draft_id, "chapters/sec1.tex", "Section 1")

    # 1. Copy directory chapters -> chapters_backup succeeds
    dir_copy = workspace_manager.copy_entry(draft_id, "chapters", "chapters_backup")
    assert dir_copy["type"] == "directory"
    assert dir_copy["path"] == "chapters_backup"
    assert (ws_dir / "chapters_backup" / "sec1.tex").exists()

    # 2. Copying directory chapters -> chapters/nested raises ValueError
    with pytest.raises(ValueError, match="subdirectory|itself"):
        workspace_manager.copy_entry(draft_id, "chapters", "chapters/nested")

    # 3. Copying directory chapters -> chapters raises ValueError
    with pytest.raises(ValueError, match="subdirectory|itself"):
        workspace_manager.copy_entry(draft_id, "chapters", "chapters")

    # 4. Non-existent source raises FileNotFoundError
    with pytest.raises(FileNotFoundError):
        workspace_manager.copy_entry(draft_id, "non_existent_folder", "somewhere")


@pytest.mark.asyncio
async def test_write_uploaded_file_valid_and_security_guards(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="Upload Test Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    ws_dir = await workspace_manager.ensure_workspace(draft)

    # 1. Upload valid .md and .png files
    res_md = workspace_manager.write_uploaded_file(
        draft_id=draft_id,
        target_dir="",
        filename="README.md",
        content_bytes=b"# Test Readme",
    )
    assert len(res_md) == 1
    assert res_md[0]["path"] == "README.md"
    assert (ws_dir / "README.md").read_bytes() == b"# Test Readme"

    res_png = workspace_manager.write_uploaded_file(
        draft_id=draft_id,
        target_dir="figures",
        filename="figure1.png",
        content_bytes=b"\x89PNG\r\n\x1a\nfake_image_bytes",
    )
    assert len(res_png) == 1
    assert res_png[0]["path"] == "figures/figure1.png"
    assert (ws_dir / "figures" / "figure1.png").exists()

    # 2. Reject disallowed extensions (.exe)
    with pytest.raises(ValueError, match="not permitted|not allowed|disallowed|forbidden"):
        workspace_manager.write_uploaded_file(
            draft_id=draft_id,
            target_dir="",
            filename="malicious.exe",
            content_bytes=b"MZ...",
        )

    # 3. Reject sensitive dotfiles (.env)
    with pytest.raises((ValueError, PermissionError)):
        workspace_manager.write_uploaded_file(
            draft_id=draft_id,
            target_dir="",
            filename=".env",
            content_bytes=b"SECRET=123",
        )

    # 4. Reject traversal filename
    with pytest.raises((ValueError, PermissionError)):
        workspace_manager.write_uploaded_file(
            draft_id=draft_id,
            target_dir="",
            filename="../../evil.tex",
            content_bytes=b"\\evil",
        )

    # 5. Reject payload > 25MB
    huge_payload = b"0" * (26 * 1024 * 1024)
    with pytest.raises(ValueError, match="exceeds"):
        workspace_manager.write_uploaded_file(
            draft_id=draft_id,
            target_dir="",
            filename="huge.tex",
            content_bytes=huge_payload,
        )


@pytest.mark.asyncio
async def test_write_uploaded_file_zip_extraction(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="Zip Upload Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    ws_dir = await workspace_manager.ensure_workspace(draft)

    # Create safe zip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("sections/intro.tex", "\\section{Introduction}")
        zf.writestr("images/diagram.png", b"\x89PNG\r\n\x1a\ndata")
    zip_bytes = buf.getvalue()

    extracted = workspace_manager.write_uploaded_file(
        draft_id=draft_id,
        target_dir="imported",
        filename="archive.zip",
        content_bytes=zip_bytes,
    )
    paths = [item["path"] for item in extracted]
    assert "imported/sections/intro.tex" in paths
    assert "imported/images/diagram.png" in paths
    assert (ws_dir / "imported" / "sections" / "intro.tex").exists()

    # Zip with Zip-Slip traversal member must be rejected
    evil_buf = io.BytesIO()
    with zipfile.ZipFile(evil_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("../../evil.tex", "\\evil")
    with pytest.raises((ValueError, PermissionError)):
        workspace_manager.write_uploaded_file(
            draft_id=draft_id,
            target_dir="",
            filename="evil.zip",
            content_bytes=evil_buf.getvalue(),
        )


@pytest.mark.asyncio
async def test_write_uploaded_file_zip_bomb_ratio_rejected(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="Zip Bomb Ratio Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    await workspace_manager.ensure_workspace(draft)

    # 2MB repetitive text compresses to < 2KB (ratio > 1000x > 50x)
    bomb_buf = io.BytesIO()
    with zipfile.ZipFile(bomb_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("sections/bomb.tex", b"0" * (2 * 1024 * 1024))
    bomb_bytes = bomb_buf.getvalue()

    with pytest.raises(ValueError, match="(?i)zip bomb|compression ratio"):
        workspace_manager.write_uploaded_file(
            draft_id=draft_id,
            target_dir="",
            filename="bomb.zip",
            content_bytes=bomb_bytes,
        )


@pytest.mark.asyncio
async def test_write_uploaded_file_zip_member_exceeds_max_bytes(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="Zip Member Limit Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    await workspace_manager.ensure_workspace(draft)

    # Member uncompressed size is 26MB > 25MB max_bytes
    big_buf = io.BytesIO()
    with zipfile.ZipFile(big_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("large.tex", b"A" * (26 * 1024 * 1024))
    big_bytes = big_buf.getvalue()

    with pytest.raises(ValueError, match="(?i)exceeds maximum|exceeds.*limit"):
        workspace_manager.write_uploaded_file(
            draft_id=draft_id,
            target_dir="",
            filename="big_member.zip",
            content_bytes=big_bytes,
            max_bytes=25 * 1024 * 1024,
        )


@pytest.mark.asyncio
async def test_write_uploaded_file_zip_total_uncompressed_exceeds_limit(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="Zip Total Limit Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    await workspace_manager.ensure_workspace(draft)

    # Total uncompressed exceeds limit
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("m1.tex", b"A" * 1000)
        zf.writestr("m2.tex", b"B" * 1000)
    zip_bytes = buf.getvalue()

    with pytest.raises(ValueError, match="(?i)Total uncompressed.*limit|exceeds limit"):
        workspace_manager.write_uploaded_file(
            draft_id=draft_id,
            target_dir="",
            filename="total_exceeded.zip",
            content_bytes=zip_bytes,
            max_total_uncompressed_bytes=1500,
        )


# ==============================================================================
# HTTP Endpoint Integration Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_rest_api_files_copy(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    # 1. Create a draft
    create_resp = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "REST Copy Test Draft", "content": "\\documentclass{article}"},
    )
    assert create_resp.status_code == 201
    draft_id = create_resp.json()["data"]["id"]

    # 2. Create a folder and file
    await async_client.post(
        f"/api/v1/drafts/{draft_id}/files/mkdir",
        headers=auth_headers,
        json={"path": "chapters"},
    )
    await async_client.put(
        f"/api/v1/drafts/{draft_id}/files/content",
        headers=auth_headers,
        json={"path": "chapters/intro.tex", "content": "\\section{Intro}"},
    )

    # 3. POST /api/v1/drafts/{id}/files:copy (duplicate intro.tex)
    copy_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/files:copy",
        headers=auth_headers,
        json={"source_path": "chapters/intro.tex", "target_path": "chapters/intro.tex"},
    )
    assert copy_resp.status_code == 200, copy_resp.text
    node = copy_resp.json()["data"]
    assert node["path"] == "chapters/intro copy.tex"
    assert node["name"] == "intro copy.tex"

    # 4. Copy folder into its own subdirectory -> 400 Bad Request
    invalid_copy_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/files:copy",
        headers=auth_headers,
        json={"source_path": "chapters", "target_path": "chapters/nested"},
    )
    assert invalid_copy_resp.status_code == 400

    # 5. Invalidate PDF cache on copying non-root file
    DraftService._draft_pdf_cache[UUID(draft_id)] = b"%PDF-1.4 mock cached pdf"
    assert DraftService._draft_pdf_cache.get(UUID(draft_id)) is not None

    copy_cache_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/files:copy",
        headers=auth_headers,
        json={"source_path": "chapters/intro.tex", "target_path": "chapters/intro_copy.tex"},
    )
    assert copy_cache_resp.status_code == 200
    assert DraftService._draft_pdf_cache.get(UUID(draft_id)) is None


@pytest.mark.asyncio
async def test_rest_api_workspace_upload(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    # 1. Create a draft
    create_resp = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "REST Upload Test Draft", "content": "\\documentclass{article}"},
    )
    assert create_resp.status_code == 201
    draft_id = create_resp.json()["data"]["id"]

    # 2. Upload single .tex file into target_dir "sections"
    tex_file = ("section2.tex", b"\\section{Section 2}\nText", "text/plain")
    upload_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/workspace/upload",
        headers=auth_headers,
        data={"target_dir": "sections"},
        files={"file": tex_file},
    )
    assert upload_resp.status_code == 200, upload_resp.text
    nodes = upload_resp.json()["data"]
    assert len(nodes) == 1
    assert nodes[0]["path"] == "sections/section2.tex"

    # 3. Upload safe .zip archive
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("sub/partA.tex", "Part A")
        zf.writestr("sub/partB.tex", "Part B")
    zip_upload_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/workspace/upload",
        headers=auth_headers,
        data={"target_dir": "bundle"},
        files={"file": ("archive.zip", buf.getvalue(), "application/zip")},
    )
    assert zip_upload_resp.status_code == 200, zip_upload_resp.text
    zip_nodes = zip_upload_resp.json()["data"]
    zip_paths = [n["path"] for n in zip_nodes]
    assert "bundle/sub/partA.tex" in zip_paths
    assert "bundle/sub/partB.tex" in zip_paths

    # 4. Reject .exe upload -> 400
    exe_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/workspace/upload",
        headers=auth_headers,
        data={"target_dir": ""},
        files={"file": ("binary.exe", b"MZ...", "application/octet-stream")},
    )
    assert exe_resp.status_code == 400

    # 5. Reject .env upload -> 400
    env_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/workspace/upload",
        headers=auth_headers,
        data={"target_dir": ""},
        files={"file": (".env", b"API_KEY=secret", "text/plain")},
    )
    assert env_resp.status_code == 400

    # 6. Reject oversized upload (> 25MB) via bounded read without unbounded RAM buffering
    huge_upload = b"X" * (25 * 1024 * 1024 + 50)
    oversized_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/workspace/upload",
        headers=auth_headers,
        data={"target_dir": ""},
        files={"file": ("too_large.tex", huge_upload, "text/plain")},
    )
    assert oversized_resp.status_code == 400
    assert oversized_resp.json()["error"]["code"] == "INVALID_UPLOAD"


@pytest.mark.asyncio
async def test_rest_api_thread_rename_and_active_threads_message_count(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    # 1. Create a draft
    create_resp = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Thread Management Draft", "content": "\\documentclass{article}"},
    )
    assert create_resp.status_code == 201
    draft_id = create_resp.json()["data"]["id"]

    # 2. Create two writing threads
    th1_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/threads",
        headers=auth_headers,
        json={"title": "Initial Thread 1"},
    )
    assert th1_resp.status_code == 201
    thread_1_id = th1_resp.json()["data"]["id"]

    th2_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/threads",
        headers=auth_headers,
        json={"title": "Thread To Archive"},
    )
    assert th2_resp.status_code == 201
    thread_2_id = th2_resp.json()["data"]["id"]

    # 3. Add 2 messages to thread 1
    db_msg1 = DraftMessageModel(
        id=uuid4(),
        user_id=current_user.id,
        thread_id=UUID(thread_1_id),
        draft_id=UUID(draft_id),
        role="user",
        content="Please review intro",
    )
    db_msg2 = DraftMessageModel(
        id=uuid4(),
        user_id=current_user.id,
        thread_id=UUID(thread_1_id),
        draft_id=UUID(draft_id),
        role="assistant",
        content="Here are suggestions",
    )
    db_session.add(db_msg1)
    db_session.add(db_msg2)

    # 4. Mark thread 2 as archived directly in DB
    th2_model = await db_session.get(ResearchSessionModel, UUID(thread_2_id))
    assert th2_model is not None
    th2_model.is_archived = True
    await db_session.flush()

    # 5. PATCH /api/v1/drafts/{id}/threads/{thread_id} to rename thread 1
    rename_resp = await async_client.patch(
        f"/api/v1/drafts/{draft_id}/threads/{thread_1_id}",
        headers=auth_headers,
        json={"title": "Polishing Chapter 1 Thread"},
    )
    assert rename_resp.status_code == 200, rename_resp.text
    renamed_data = rename_resp.json()["data"]
    assert renamed_data["title"] == "Polishing Chapter 1 Thread"
    assert renamed_data["id"] == thread_1_id

    # 6. GET /api/v1/drafts/{id}/threads
    # Verifies archived thread 2 is omitted and thread 1 includes message_count=2
    list_resp = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads",
        headers=auth_headers,
    )
    assert list_resp.status_code == 200
    threads = list_resp.json()["data"]
    thread_ids = [t["id"] for t in threads]
    assert thread_1_id in thread_ids
    assert thread_2_id not in thread_ids  # Archived thread must be omitted

    active_th1 = next(t for t in threads if t["id"] == thread_1_id)
    assert active_th1["message_count"] == 2


@pytest.mark.asyncio
async def test_delete_workspace_entry_draft_asset_sync_and_no_resurrection(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
    tmp_path: Path,
) -> None:
    # 1. Create a draft
    create_resp = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={
            "title": "Delete Asset Sync Draft",
            "content": "\\documentclass{article}\\begin{document}Hello\\end{document}",
        },
    )
    assert create_resp.status_code == 201
    draft_id = create_resp.json()["data"]["id"]
    draft_uuid = UUID(draft_id)

    # 2. Setup asset files in external storage
    storage_dir = tmp_path / "mock_storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    asset_file1 = storage_dir / "img-1.jpeg"
    asset_file1.write_bytes(b"\xff\xd8\xff\xe0JPEG_DATA_1")
    asset_file2 = storage_dir / "img-2.jpeg"
    asset_file2.write_bytes(b"\xff\xd8\xff\xe0JPEG_DATA_2")

    # Insert DraftAssetModel records in DB
    asset1 = DraftAssetModel(
        id=uuid4(),
        user_id=current_user.id,
        draft_id=draft_uuid,
        file_name="pdf-images/img-1.jpeg",
        mime_type="image/jpeg",
        byte_size=len(asset_file1.read_bytes()),
        storage_path=str(asset_file1),
    )
    asset2 = DraftAssetModel(
        id=uuid4(),
        user_id=current_user.id,
        draft_id=draft_uuid,
        file_name="pdf-images/img-2.jpeg",
        mime_type="image/jpeg",
        byte_size=len(asset_file2.read_bytes()),
        storage_path=str(asset_file2),
    )
    db_session.add(asset1)
    db_session.add(asset2)
    await db_session.commit()

    # 3. GET /api/v1/drafts/{id}/files to trigger hydration
    list_resp = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files",
        headers=auth_headers,
    )
    assert list_resp.status_code == 200
    files_data = list_resp.json()["data"]
    all_paths = [node["path"] for node in files_data]
    assert "pdf-images/img-2.jpeg" in all_paths

    # 4. DELETE /api/v1/drafts/{id}/files?path=pdf-images/img-2.jpeg
    del_resp = await async_client.delete(
        f"/api/v1/drafts/{draft_id}/files",
        headers=auth_headers,
        params={"path": "pdf-images/img-2.jpeg"},
    )
    assert del_resp.status_code == 200, del_resp.text

    # 5. Check that DraftAssetModel row is deleted in DB
    asset2_query = await db_session.execute(
        select(DraftAssetModel).where(
            DraftAssetModel.draft_id == draft_uuid,
            DraftAssetModel.file_name == "pdf-images/img-2.jpeg",
        )
    )
    assert asset2_query.scalar_one_or_none() is None

    # Check underlying storage_path file is unlinked
    assert not asset_file2.exists()

    # 6. Verify subsequent list_workspace_files MUST NOT resurrect pdf-images/img-2.jpeg
    list_resp2 = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files",
        headers=auth_headers,
    )
    assert list_resp2.status_code == 200
    paths_after = [node["path"] for node in list_resp2.json()["data"]]
    assert "pdf-images/img-2.jpeg" not in paths_after
    assert "pdf-images/img-1.jpeg" in paths_after

    # 7. Delete entire folder pdf-images
    del_folder_resp = await async_client.delete(
        f"/api/v1/drafts/{draft_id}/files",
        headers=auth_headers,
        params={"path": "pdf-images"},
    )
    assert del_folder_resp.status_code == 200, del_folder_resp.text

    # Check that remaining asset row is deleted in DB and storage file unlinked
    asset1_query = await db_session.execute(
        select(DraftAssetModel).where(
            DraftAssetModel.draft_id == draft_uuid,
            DraftAssetModel.file_name == "pdf-images/img-1.jpeg",
        )
    )
    assert asset1_query.scalar_one_or_none() is None
    assert not asset_file1.exists()

    # 8. Subsequent list_workspace_files MUST NOT resurrect pdf-images or pdf-images/img-1.jpeg
    list_resp3 = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files",
        headers=auth_headers,
    )
    assert list_resp3.status_code == 200
    final_paths = [node["path"] for node in list_resp3.json()["data"]]
    assert not any(p.startswith("pdf-images") for p in final_paths)


@pytest.mark.asyncio
async def test_rename_workspace_entry_draft_asset_sync_and_no_resurrection(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
    tmp_path: Path,
) -> None:
    # 1. Create a draft
    create_resp = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={
            "title": "Rename Asset Sync Draft",
            "content": "\\documentclass{article}\\begin{document}Hello\\end{document}",
        },
    )
    assert create_resp.status_code == 201
    draft_id = create_resp.json()["data"]["id"]
    draft_uuid = UUID(draft_id)

    # 2. Setup asset files in external storage
    storage_dir = tmp_path / "mock_storage_rename"
    storage_dir.mkdir(parents=True, exist_ok=True)
    asset_file = storage_dir / "img-2.jpeg"
    asset_file.write_bytes(b"\xff\xd8\xff\xe0JPEG_DATA_RENAME")

    asset = DraftAssetModel(
        id=uuid4(),
        user_id=current_user.id,
        draft_id=draft_uuid,
        file_name="pdf-images/img-2.jpeg",
        mime_type="image/jpeg",
        byte_size=len(asset_file.read_bytes()),
        storage_path=str(asset_file),
    )
    db_session.add(asset)
    await db_session.commit()

    # 3. Rename file: pdf-images/img-2.jpeg -> figures/img-2.jpeg
    rename_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/files/rename",
        headers=auth_headers,
        json={"old_path": "pdf-images/img-2.jpeg", "new_path": "figures/img-2.jpeg"},
    )
    assert rename_resp.status_code == 200, rename_resp.text
    renamed_data = rename_resp.json()["data"]
    assert renamed_data["path"] == "figures/img-2.jpeg"

    # 4. Check DB row updated
    updated_query = await db_session.execute(
        select(DraftAssetModel).where(
            DraftAssetModel.draft_id == draft_uuid,
            DraftAssetModel.file_name == "figures/img-2.jpeg",
        )
    )
    assert updated_query.scalar_one_or_none() is not None

    old_query = await db_session.execute(
        select(DraftAssetModel).where(
            DraftAssetModel.draft_id == draft_uuid,
            DraftAssetModel.file_name == "pdf-images/img-2.jpeg",
        )
    )
    assert old_query.scalar_one_or_none() is None

    # 5. Subsequent GET /files MUST NOT resurrect old path
    list_resp = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files",
        headers=auth_headers,
    )
    assert list_resp.status_code == 200
    paths = [node["path"] for node in list_resp.json()["data"]]
    assert "figures/img-2.jpeg" in paths
    assert "pdf-images/img-2.jpeg" not in paths

    # 6. Rename folder: figures -> illustrations
    rename_folder_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/files/rename",
        headers=auth_headers,
        json={"old_path": "figures", "new_path": "illustrations"},
    )
    assert rename_folder_resp.status_code == 200, rename_folder_resp.text

    # DB row should have updated prefix
    folder_updated_query = await db_session.execute(
        select(DraftAssetModel).where(
            DraftAssetModel.draft_id == draft_uuid,
            DraftAssetModel.file_name == "illustrations/img-2.jpeg",
        )
    )
    assert folder_updated_query.scalar_one_or_none() is not None

    # GET /files must have illustrations/img-2.jpeg and not figures
    list_resp2 = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files",
        headers=auth_headers,
    )
    assert list_resp2.status_code == 200
    paths2 = [node["path"] for node in list_resp2.json()["data"]]
    assert "illustrations/img-2.jpeg" in paths2
    assert "figures/img-2.jpeg" not in paths2


@pytest.mark.asyncio
async def test_get_workspace_raw_file_preview_endpoint(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
    tmp_path: Path,
) -> None:
    # 1. Create a draft
    create_resp = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={
            "title": "Raw File Preview Draft",
            "content": "\\documentclass{article}\\begin{document}Hello\\end{document}",
        },
    )
    assert create_resp.status_code == 201
    draft_id = create_resp.json()["data"]["id"]
    draft_uuid = UUID(draft_id)

    # 2. Add an image asset to DB
    storage_dir = tmp_path / "mock_storage_raw"
    storage_dir.mkdir(parents=True, exist_ok=True)
    raw_img_bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"TEST_IMAGE_BYTES"
    asset_file = storage_dir / "img-2.jpeg"
    asset_file.write_bytes(raw_img_bytes)

    asset = DraftAssetModel(
        id=uuid4(),
        user_id=current_user.id,
        draft_id=draft_uuid,
        file_name="pdf-images/img-2.jpeg",
        mime_type="image/jpeg",
        byte_size=len(raw_img_bytes),
        storage_path=str(asset_file),
    )
    db_session.add(asset)
    await db_session.commit()

    # 3. GET /api/v1/drafts/{id}/files/raw?path=pdf-images/img-2.jpeg -> 200 OK
    raw_resp = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files/raw",
        headers=auth_headers,
        params={"path": "pdf-images/img-2.jpeg"},
    )
    assert raw_resp.status_code == 200, raw_resp.text
    assert raw_resp.content == raw_img_bytes
    assert raw_resp.headers["content-type"].startswith("image/jpeg")

    # 4. Traversal attack -> 400 Bad Request
    traversal_resp = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files/raw",
        headers=auth_headers,
        params={"path": "../../../etc/passwd"},
    )
    assert traversal_resp.status_code == 400

    # 5. Unsupported binary like .exe -> 400 Bad Request
    exe_resp = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files/raw",
        headers=auth_headers,
        params={"path": "malicious.exe"},
    )
    assert exe_resp.status_code == 400

    # 6. Missing file with allowed extension -> 404 Not Found
    missing_resp = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files/raw",
        headers=auth_headers,
        params={"path": "pdf-images/non_existent.jpeg"},
    )
    assert missing_resp.status_code == 404

    # 7. Unauthenticated request -> 401 Unauthorized
    unauth_resp = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files/raw",
        params={"path": "pdf-images/img-2.jpeg"},
    )
    assert unauth_resp.status_code == 401
