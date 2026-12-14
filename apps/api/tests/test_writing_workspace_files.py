"""Tests for Local Persistent Project Workspace (WritingWorkspaceManager),
Multi-File REST APIs & Multi-File CLSI Compiler Integration.
"""

from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.core.config import settings
from api.db.models.draft import DraftModel
from api.db.models.user import UserModel
from api.schemas.draft import UpdateDraftRequest
from api.services.auth_service import AuthService
from api.services.clsi_latex_compiler import CLSILatexCompiler
from api.services.draft_service import DraftService
from api.services.writing_workspace_manager import WritingWorkspaceManager
from httpx import AsyncClient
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


@pytest.mark.asyncio
async def test_ensure_workspace_hydrates_root_and_survives_rehydration(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    """Hydrating a draft writes main.tex, references.bib, and assets without overwriting

    existing nested files on subsequent ensure_workspace calls.
    """
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="Test Workspace Draft",
        content=r"\documentclass{article}\begin{document}Original Main\end{document}",
        bib_content="@article{test2026, title={Original Bib}}",
        version=1,
    )

    # 1. First ensure_workspace hydrates main.tex and references.bib
    ws_path = await workspace_manager.ensure_workspace(draft)
    assert ws_path.is_dir()
    assert (ws_path / "main.tex").read_text(encoding="utf-8") == draft.content
    assert (ws_path / "references.bib").read_text(encoding="utf-8") == draft.bib_content

    # 2. Add nested files and modify a custom file
    workspace_manager.create_folder(draft_id, "chapters")
    workspace_manager.write_text_file(
        draft_id,
        "chapters/intro.tex",
        r"\section{Introduction}" + "\n" + "This is chapter 1.",
    )

    # 3. Modify main.tex on disk directly
    (ws_path / "main.tex").write_text("Modified main locally", encoding="utf-8")

    # 4. Second ensure_workspace without sync_root_tex MUST NOT clobber chapters/intro.tex or modified main.tex
    await workspace_manager.ensure_workspace(draft, sync_root_tex=False)
    assert (ws_path / "chapters" / "intro.tex").exists()
    assert "This is chapter 1" in (ws_path / "chapters" / "intro.tex").read_text(encoding="utf-8")
    assert (ws_path / "main.tex").read_text(encoding="utf-8") == "Modified main locally"

    # 5. With sync_root_tex=True, main.tex and references.bib are synced back from draft model,
    # but nested files still survive
    await workspace_manager.ensure_workspace(draft, sync_root_tex=True)
    assert (ws_path / "main.tex").read_text(encoding="utf-8") == draft.content
    assert (ws_path / "chapters" / "intro.tex").exists()


@pytest.mark.asyncio
async def test_workspace_files_crud_tree_and_line_counting(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    """Creating nested files, folders, dotfiles (.latexmkrc), AGENTS.md, listing tree,

    reading line count, editing content, renaming, and deleting non-root file.
    """
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="CRUD Draft",
        content="\\documentclass{article}\n\\begin{document}\nMain\n\\end{document}\n",
        bib_content="",
        version=1,
    )
    await workspace_manager.ensure_workspace(draft)

    # Create folder config and nested file
    workspace_manager.create_folder(draft_id, "config")
    workspace_manager.write_text_file(draft_id, "config/preamble.tex", "% Preamble settings\n")

    # Create .latexmkrc and AGENTS.md
    latexmkrc_content = "$pdf_mode = 1;\n$post_mode = 0;\n"
    workspace_manager.write_text_file(draft_id, ".latexmkrc", latexmkrc_content)
    workspace_manager.write_text_file(draft_id, "AGENTS.md", "# Agent instructions\n")

    # Create nested chapters/intro.tex
    workspace_manager.create_folder(draft_id, "chapters")
    intro_content = "\\section{Intro}\nLine 2\nLine 3\n"
    res = workspace_manager.write_text_file(draft_id, "chapters/intro.tex", intro_content)
    assert res["path"] == "chapters/intro.tex"
    assert res["total_lines"] == 3
    assert res["size"] == len(intro_content.encode("utf-8"))

    # Read file and verify line count
    read_res = workspace_manager.read_text_file(draft_id, "chapters/intro.tex")
    assert read_res["content"] == intro_content
    assert read_res["total_lines"] == 3

    # Read .latexmkrc
    rc_res = workspace_manager.read_text_file(draft_id, ".latexmkrc")
    assert rc_res["content"] == latexmkrc_content

    # List tree
    tree = workspace_manager.list_files_tree(draft_id)
    paths = [item["path"] for item in tree]
    assert "main.tex" in paths
    assert "references.bib" in paths
    assert ".latexmkrc" in paths
    assert "AGENTS.md" in paths
    assert "chapters" in paths or "chapters/intro.tex" in paths

    # Verify compiler cache directories (.cache/tectonic, .cache/fontconfig) are hidden from explorer
    ws_dir = workspace_manager.get_workspace_dir(draft_id)
    (ws_dir / ".cache" / "tectonic" / "bundles").mkdir(parents=True, exist_ok=True)
    (ws_dir / ".cache" / "tectonic" / "bundles" / "article.cls").write_text("% cache\n")
    (ws_dir / ".cache" / "fontconfig").mkdir(parents=True, exist_ok=True)
    (ws_dir / ".cache" / "fontconfig" / "CACHEDIR.TAG").write_text("Signature\n")

    # Verify is_build_artifact classification
    workspace_manager.write_text_file(draft_id, "main.aux", "\\relax\n")
    tree_after_aux = workspace_manager.list_files_tree(draft_id)
    paths_after_cache = [n["path"] for n in tree_after_aux]
    assert not any(".cache" in p for p in paths_after_cache)
    aux_node = next(n for n in tree_after_aux if n["path"] == "main.aux")
    assert aux_node["is_build_artifact"] is True

    rc_node = next(n for n in tree_after_aux if n["path"] == ".latexmkrc")
    assert rc_node["is_build_artifact"] is False
    assert rc_node["is_text"] is True

    # Rename non-root file
    workspace_manager.rename_entry(draft_id, "chapters/intro.tex", "chapters/introduction.tex")
    renamed_read = workspace_manager.read_text_file(draft_id, "chapters/introduction.tex")
    assert renamed_read["content"] == intro_content

    # Delete non-root file
    del_res = workspace_manager.delete_entry(draft_id, "chapters/introduction.tex")
    assert del_res["deleted"] is True
    with pytest.raises(FileNotFoundError):
        workspace_manager.read_text_file(draft_id, "chapters/introduction.tex")


@pytest.mark.asyncio
async def test_workspace_security_guards(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    """Security invariants: directory traversal, symlink escapes, .env / .git access,

    and deleting or renaming main.tex are strictly rejected with ValueError or PermissionError.
    """
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="Security Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    ws_dir = await workspace_manager.ensure_workspace(draft)

    # 1. Directory traversal rejection
    with pytest.raises(ValueError):
        workspace_manager.read_text_file(draft_id, "../../etc/passwd")

    with pytest.raises(ValueError):
        workspace_manager.write_text_file(draft_id, "../escape.tex", "hack")

    with pytest.raises(ValueError):
        workspace_manager.create_folder(draft_id, "../escape_dir")

    # 2. Deleting or renaming main.tex is forbidden
    with pytest.raises(ValueError, match="main.tex"):
        workspace_manager.delete_entry(draft_id, "main.tex")

    with pytest.raises(ValueError, match="main.tex"):
        workspace_manager.rename_entry(draft_id, "main.tex", "renamed_main.tex")

    # 3. Environment files and .git access are forbidden
    with pytest.raises(PermissionError):
        workspace_manager.write_text_file(draft_id, ".env", "SECRET=123")

    with pytest.raises(PermissionError):
        workspace_manager.read_text_file(draft_id, ".env")

    with pytest.raises(PermissionError):
        workspace_manager.write_text_file(draft_id, ".git/config", "repo")

    # 4. Symlink escape rejection
    outside_file = ws_dir.parent / "outside_secret.txt"
    outside_file.write_text("SUPER_SECRET_HOST_DATA", encoding="utf-8")

    symlink_target = ws_dir / "evil_symlink.txt"
    try:
        os.symlink(outside_file, symlink_target)
    except OSError:
        pytest.skip("Symlink creation not supported in this environment")

    with pytest.raises((ValueError, PermissionError)):
        workspace_manager.read_text_file(draft_id, "evil_symlink.txt")


@pytest.mark.asyncio
async def test_collect_workspace_assets_for_compiler(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    """collect_workspace_assets collects all non-root and auxiliary source files

    (.latexmkrc, chapters/intro.tex, styles/my.sty) while excluding main.tex, references.bib,
    and build artifacts (.aux, .fls, etc.).
    """
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="Compiler Assets Draft",
        content="\\documentclass{article}",
        bib_content="@article{key, title={Title}}",
        version=1,
    )
    await workspace_manager.ensure_workspace(draft)

    workspace_manager.write_text_file(draft_id, ".latexmkrc", "$pdf_mode=1;\n")
    workspace_manager.create_folder(draft_id, "chapters")
    workspace_manager.write_text_file(draft_id, "chapters/intro.tex", "\\section{Intro}\n")
    workspace_manager.create_folder(draft_id, "styles")
    workspace_manager.write_text_file(draft_id, "styles/custom.sty", "\\ProvidesPackage{custom}\n")

    # Build artifacts that should be excluded
    workspace_manager.write_text_file(draft_id, "main.aux", "\\relax\n")
    workspace_manager.write_text_file(draft_id, "output.fls", "output\n")

    assets = workspace_manager.collect_workspace_assets(draft_id)
    filenames = [a["filename"] for a in assets]

    # main.tex and references.bib should not be in collected assets
    assert "main.tex" not in filenames
    assert "references.bib" not in filenames

    # Build artifacts should not be in collected assets
    assert "main.aux" not in filenames
    assert "output.fls" not in filenames

    # Auxiliary source files must be included
    assert ".latexmkrc" in filenames
    assert "chapters/intro.tex" in filenames
    assert "styles/custom.sty" in filenames

    # Verify storage_path is present and valid
    for item in assets:
        assert "storage_path" in item
        assert os.path.exists(item["storage_path"])


@pytest.mark.asyncio
async def test_draft_service_write_mirrors_main_tex_and_increments_version(
    current_user: UserModel,
    db_session: AsyncSession,
    workspace_tmp_dir: Path,
) -> None:
    """Updating main.tex or references.bib via DraftService.write_workspace_file

    mirrors changes back to DraftModel, creates previous_snapshot, and increments draft.version.
    """
    manager = WritingWorkspaceManager(base_dir=workspace_tmp_dir)
    service = DraftService(db=db_session, workspace_manager=manager)

    user_id = current_user.id
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=user_id,
        title="Mirror Test Draft",
        content="\\documentclass{article}\n\\begin{document}V1\\end{document}",
        bib_content="@article{v1, title={V1}}",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    # 1. Write non-root file does NOT mutate DraftModel.content or bump draft.version
    res_chapter = await service.write_workspace_file(
        user_id=user_id,
        draft_id=draft_id,
        rel_path="chapters/sec1.tex",
        content="\\section{Sec 1}",
    )
    assert res_chapter["path"] == "chapters/sec1.tex"
    await db_session.refresh(draft)
    assert draft.version == 1
    assert draft.previous_snapshot is None

    # 2. Write main.tex DOES mutate DraftModel.content, sets previous_snapshot, and increments version
    new_main = "\\documentclass{article}\n\\begin{document}V2\\end{document}"
    res_main = await service.write_workspace_file(
        user_id=user_id,
        draft_id=draft_id,
        rel_path="main.tex",
        content=new_main,
    )
    assert res_main["version"] == 2
    await db_session.refresh(draft)
    assert draft.version == 2
    assert draft.content == new_main
    assert draft.previous_snapshot is not None
    assert (
        draft.previous_snapshot["undo"]["content"]
        == "\\documentclass{article}\n\\begin{document}V1\\end{document}"
    )
    assert draft.previous_snapshot["undo"]["version"] == 1

    # 3. Write references.bib DOES mutate DraftModel.bib_content and increments version
    new_bib = "@article{v2, title={V2}}"
    res_bib = await service.write_workspace_file(
        user_id=user_id,
        draft_id=draft_id,
        rel_path="references.bib",
        content=new_bib,
    )
    assert res_bib["version"] == 3
    await db_session.refresh(draft)
    assert draft.version == 3
    assert draft.bib_content == new_bib
    assert draft.previous_snapshot["undo"]["bib_content"] == "@article{v1, title={V1}}"


@pytest.mark.asyncio
async def test_compile_draft_clsi_integrates_workspace_assets(
    current_user: UserModel,
    db_session: AsyncSession,
    workspace_tmp_dir: Path,
) -> None:
    """DraftService.compile_draft_clsi passes nested workspace files into CLSILatexCompiler.compile."""
    manager = WritingWorkspaceManager(base_dir=workspace_tmp_dir)
    mock_clsi_compiler = MagicMock(spec=CLSILatexCompiler)
    mock_clsi_compiler.compile = AsyncMock(
        return_value={
            "success": True,
            "pdf_path": None,
            "status": "compiled",
            "diagnostics": [],
        }
    )

    service = DraftService(
        db=db_session,
        clsi_compiler=mock_clsi_compiler,
        workspace_manager=manager,
    )

    user_id = current_user.id
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=user_id,
        title="CLSI Integration Draft",
        content="\\documentclass{article}\\begin{document}\\input{chapters/intro.tex}\\end{document}",
        bib_content="",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    # Hydrate and add nested chapter and .latexmkrc
    await manager.ensure_workspace(draft)
    manager.create_folder(draft_id, "chapters")
    manager.write_text_file(draft_id, "chapters/intro.tex", "\\section{Intro}")
    manager.write_text_file(draft_id, ".latexmkrc", "$pdf_mode=1;\n")

    # Run compile_draft_clsi
    result = await service.compile_draft_clsi(user_id=user_id, draft_id=draft_id)
    assert result["success"] is True

    # Verify mock_clsi_compiler.compile was called with merged assets
    mock_clsi_compiler.compile.assert_awaited_once()
    kwargs = mock_clsi_compiler.compile.await_args.kwargs
    assert kwargs["draft_id"] == draft_id
    passed_assets = kwargs["assets"]
    asset_filenames = [a["filename"] for a in passed_assets]
    assert "chapters/intro.tex" in asset_filenames
    assert ".latexmkrc" in asset_filenames


@pytest.mark.asyncio
async def test_workspace_files_rest_endpoints(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Full HTTP integration tests for all 6 workspace REST endpoints:

    1. GET /drafts/{id}/files
    2. GET /drafts/{id}/files/content?path=...
    3. PUT /drafts/{id}/files/content
    4. POST /drafts/{id}/files/mkdir
    5. POST /drafts/{id}/files/rename
    6. DELETE /drafts/{id}/files?path=...
    """
    # Point settings.WRITING_WORKSPACES_DIR to tmp_path
    monkeypatch.setattr(settings, "WRITING_WORKSPACES_DIR", str(tmp_path / "rest_workspaces"))

    # Create draft
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=current_user.id,
        title="REST Files Draft",
        content="\\documentclass{article}\n\\begin{document}\nHello REST\n\\end{document}\n",
        bib_content="@article{rest2026, title={REST}}",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    # 1. GET /api/v1/drafts/{id}/files
    resp_list = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files",
        headers=auth_headers,
    )
    assert resp_list.status_code == 200, resp_list.text
    files_data = resp_list.json()["data"]
    paths = [f["path"] for f in files_data]
    assert "main.tex" in paths
    assert "references.bib" in paths

    # 2. GET /api/v1/drafts/{id}/files/content?path=main.tex
    resp_get_main = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files/content?path=main.tex",
        headers=auth_headers,
    )
    assert resp_get_main.status_code == 200
    main_json = resp_get_main.json()["data"]
    assert "Hello REST" in main_json["content"]
    assert main_json["path"] == "main.tex"
    assert main_json["total_lines"] >= 3

    # 3. POST /api/v1/drafts/{id}/files/mkdir
    resp_mkdir = await async_client.post(
        f"/api/v1/drafts/{draft_id}/files/mkdir",
        headers=auth_headers,
        json={"path": "sections"},
    )
    assert resp_mkdir.status_code in (200, 201)

    # 4. PUT /api/v1/drafts/{id}/files/content (create new nested file)
    resp_put_file = await async_client.put(
        f"/api/v1/drafts/{draft_id}/files/content",
        headers=auth_headers,
        json={
            "path": "sections/sec1.tex",
            "content": "\\section{First Section}\nSome text here.\n",
        },
    )
    assert resp_put_file.status_code == 200
    sec_json = resp_put_file.json()["data"]
    assert sec_json["path"] == "sections/sec1.tex"
    assert sec_json["total_lines"] == 2

    # 5. POST /api/v1/drafts/{id}/files/rename
    resp_rename = await async_client.post(
        f"/api/v1/drafts/{draft_id}/files/rename",
        headers=auth_headers,
        json={
            "old_path": "sections/sec1.tex",
            "new_path": "sections/section1.tex",
        },
    )
    assert resp_rename.status_code == 200

    # Verify old file is gone and new file is readable
    resp_get_old = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files/content?path=sections/sec1.tex",
        headers=auth_headers,
    )
    assert resp_get_old.status_code == 404

    resp_get_new = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files/content?path=sections/section1.tex",
        headers=auth_headers,
    )
    assert resp_get_new.status_code == 200
    assert "First Section" in resp_get_new.json()["data"]["content"]

    # 6. DELETE /api/v1/drafts/{id}/files?path=sections/section1.tex
    resp_del = await async_client.delete(
        f"/api/v1/drafts/{draft_id}/files?path=sections/section1.tex",
        headers=auth_headers,
    )
    assert resp_del.status_code == 200
    assert resp_del.json()["data"]["deleted"] is True

    # 7. Security: Attempt to delete main.tex must return 400
    resp_del_main = await async_client.delete(
        f"/api/v1/drafts/{draft_id}/files?path=main.tex",
        headers=auth_headers,
    )
    assert resp_del_main.status_code == 400

    # 8. Security: Path traversal must return 400
    resp_trav = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files/content?path=../../etc/passwd",
        headers=auth_headers,
    )
    assert resp_trav.status_code in (400, 403)


@pytest.mark.asyncio
async def test_binary_file_read_guards(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Reading binary files via WorkspaceManager or GET content endpoint returns 415 / ValueError."""
    ws_dir = tmp_path / "bin_workspaces"
    monkeypatch.setattr(settings, "WRITING_WORKSPACES_DIR", str(ws_dir))
    manager = WritingWorkspaceManager(base_dir=ws_dir)

    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=current_user.id,
        title="Binary Guard Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    await manager.ensure_workspace(draft)
    # Write a simulated binary PNG file
    png_path = manager.get_workspace_dir(draft_id) / "figure.png"
    png_path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")

    # Manager read_text_file raises ValueError
    with pytest.raises(ValueError, match="binary"):
        manager.read_text_file(draft_id, "figure.png")

    # HTTP GET /drafts/{id}/files/content returns 415
    resp = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files/content?path=figure.png",
        headers=auth_headers,
    )
    assert resp.status_code == 415


@pytest.mark.asyncio
async def test_clsi_compiler_materializes_nested_and_latexmkrc(
    tmp_path: Path,
) -> None:
    """CLSILatexCompiler materializes .latexmkrc and nested files into draft_dir without error."""
    work_dir = tmp_path / "clsi_work"
    compiler = CLSILatexCompiler(work_dir=str(work_dir))
    draft_id = uuid4()

    assets = [
        {"filename": ".latexmkrc", "content": "$pdf_mode = 1;\n"},
        {"filename": "chapters/intro.tex", "content": "\\section{Intro}\nHello from chapter.\n"},
        {"filename": "figures/plot.txt", "content": "1,2,3\n"},
    ]

    # We mock latexmk process execution or test compilation setup
    # If latexmk is present, compiler runs; if not, compile returns error diagnostic,
    # but the files MUST still be materialized on disk in draft_dir!
    await compiler.compile(
        draft_id=draft_id,
        main_tex="\\documentclass{article}\\begin{document}\\input{chapters/intro.tex}\\end{document}",
        bib_content="",
        assets=assets,
    )

    draft_dir = work_dir / str(draft_id)
    assert (draft_dir / "main.tex").exists()
    assert (draft_dir / ".latexmkrc").exists()
    assert (draft_dir / ".latexmkrc").read_text(encoding="utf-8") == "$pdf_mode = 1;\n"
    assert (draft_dir / "chapters" / "intro.tex").exists()
    assert "Hello from chapter" in (draft_dir / "chapters" / "intro.tex").read_text(
        encoding="utf-8"
    )
    assert (draft_dir / "figures" / "plot.txt").exists()


@pytest.mark.asyncio
async def test_workspace_role_permissions_forbidden_for_viewer(
    db_session: AsyncSession,
    workspace_tmp_dir: Path,
) -> None:
    """Users with only VIEWER role cannot write, mkdir, rename, or delete workspace files."""
    manager = WritingWorkspaceManager(base_dir=workspace_tmp_dir)
    service = DraftService(db=db_session, workspace_manager=manager)

    owner_user = UserModel(
        id=uuid4(),
        email=f"owner.{uuid4().hex[:6]}@vnu.edu.vn",
        hashed_password="hash",
        full_name="Owner User",
        is_active=True,
    )
    viewer_user = UserModel(
        id=uuid4(),
        email=f"viewer.{uuid4().hex[:6]}@vnu.edu.vn",
        hashed_password="hash",
        full_name="Viewer User",
        is_active=True,
    )
    db_session.add_all([owner_user, viewer_user])
    await db_session.commit()

    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=owner_user.id,
        title="Role Guard Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    # Share with viewer as "viewer"
    DraftService._draft_share_cache[draft_id] = {
        "collaborators": [
            {"user_id": viewer_user.id, "email": viewer_user.email, "permission": "viewer"}
        ]
    }

    # Viewer CAN read
    files = await service.list_workspace_files(user_id=viewer_user.id, draft_id=draft_id)
    assert any(f["path"] == "main.tex" for f in files)

    content = await service.read_workspace_file(
        user_id=viewer_user.id, draft_id=draft_id, rel_path="main.tex"
    )
    assert "\\documentclass{article}" in content["content"]

    # Viewer CANNOT write
    from core.domain.exceptions import DraftRoleForbiddenError

    with pytest.raises(DraftRoleForbiddenError):
        await service.write_workspace_file(
            user_id=viewer_user.id,
            draft_id=draft_id,
            rel_path="chapters/hack.tex",
            content="hacked",
        )

    with pytest.raises(DraftRoleForbiddenError):
        await service.create_workspace_folder(
            user_id=viewer_user.id,
            draft_id=draft_id,
            rel_path="forbidden_dir",
        )

    with pytest.raises(DraftRoleForbiddenError):
        await service.rename_workspace_entry(
            user_id=viewer_user.id,
            draft_id=draft_id,
            old_path="references.bib",
            new_path="refs_renamed.bib",
        )

    with pytest.raises(DraftRoleForbiddenError):
        await service.delete_workspace_entry(
            user_id=viewer_user.id,
            draft_id=draft_id,
            rel_path="references.bib",
        )


@pytest.mark.asyncio
async def test_rename_overwriting_main_tex_is_forbidden(
    workspace_manager: WritingWorkspaceManager,
) -> None:
    """Renaming an entry onto main.tex must be rejected with ValueError to protect root document."""
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=uuid4(),
        title="Rename Guard Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    await workspace_manager.ensure_workspace(draft)
    workspace_manager.write_text_file(draft_id, "chapters/intro.tex", "\\section{Intro}")

    with pytest.raises(ValueError, match="main.tex"):
        workspace_manager.rename_entry(draft_id, "chapters/intro.tex", "main.tex")


@pytest.mark.asyncio
async def test_workspace_manager_instances_share_lock_on_same_loop(
    workspace_tmp_dir: Path,
) -> None:
    """Separate WritingWorkspaceManager instances share the identical asyncio.Lock for the same draft_id."""
    manager1 = WritingWorkspaceManager(base_dir=workspace_tmp_dir)
    manager2 = WritingWorkspaceManager(base_dir=workspace_tmp_dir)

    draft_id = uuid4()
    lock1 = manager1.get_lock(draft_id)
    lock2 = manager2.get_lock(draft_id)

    assert lock1 is lock2


@pytest.mark.asyncio
async def test_export_submission_bundle_includes_workspace_assets(
    current_user: UserModel,
    db_session: AsyncSession,
    workspace_tmp_dir: Path,
) -> None:
    """export_submission_bundle bundles nested workspace files and .latexmkrc into the camera-ready ZIP."""
    manager = WritingWorkspaceManager(base_dir=workspace_tmp_dir)
    service = DraftService(db=db_session, workspace_manager=manager)

    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=current_user.id,
        title="Export Bundle Multi-File Draft",
        content="\\documentclass{article}\\begin{document}\\input{chapters/intro.tex}\\end{document}",
        bib_content="@article{test2026, title={Paper}}",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    # Hydrate and create nested chapter + .latexmkrc
    await manager.ensure_workspace(draft)
    manager.create_folder(draft_id, "chapters")
    manager.write_text_file(
        draft_id, "chapters/intro.tex", "\\section{Introduction}\nMulti-file content.\n"
    )
    manager.write_text_file(draft_id, ".latexmkrc", "$pdf_mode = 1;\n")

    zip_bytes = await service.export_submission_bundle(
        user_id=current_user.id,
        draft_id=draft_id,
    )

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        namelist = zf.namelist()
        assert "main.tex" in namelist
        assert "references.bib" in namelist
        assert ".latexmkrc" in namelist
        assert "chapters/intro.tex" in namelist
        assert b"Multi-file content" in zf.read("chapters/intro.tex")


@pytest.mark.asyncio
async def test_update_draft_and_undo_refresh_workspace_files_on_disk(
    current_user: UserModel,
    db_session: AsyncSession,
    workspace_tmp_dir: Path,
) -> None:
    """update_draft and undo_draft_snapshot keep main.tex and references.bib on disk in sync with DB."""
    manager = WritingWorkspaceManager(base_dir=workspace_tmp_dir)
    service = DraftService(db=db_session, workspace_manager=manager)

    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=current_user.id,
        title="Disk Sync Draft",
        content="\\documentclass{article}\n\\begin{document}V1\\end{document}",
        bib_content="@article{v1, title={V1}}",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    # 1. Hydrate initially
    ws_dir = await manager.ensure_workspace(draft)
    assert (ws_dir / "main.tex").read_text(encoding="utf-8") == draft.content

    # 2. Update via write_workspace_file so an undo snapshot exists
    await service.write_workspace_file(
        user_id=current_user.id,
        draft_id=draft_id,
        rel_path="main.tex",
        content="\\documentclass{article}\n\\begin{document}V2\\end{document}",
    )
    assert (ws_dir / "main.tex").read_text(
        encoding="utf-8"
    ) == "\\documentclass{article}\n\\begin{document}V2\\end{document}"

    # 3. Update via service.update_draft (e.g. REST PUT /drafts/{id})
    v3_content = "\\documentclass{article}\n\\begin{document}V3 REST\\end{document}"
    v3_bib = "@article{v3, title={V3}}"
    await service.update_draft(
        user_id=current_user.id,
        draft_id=draft_id,
        request=UpdateDraftRequest(
            version=2,
            content=v3_content,
            bib_content=v3_bib,
        ),
    )
    # Verify disk files were refreshed by ensure_workspace(sync_root_tex=True)
    assert (ws_dir / "main.tex").read_text(encoding="utf-8") == v3_content
    assert (ws_dir / "references.bib").read_text(encoding="utf-8") == v3_bib

    # 4. Undo snapshot via service.undo_draft_snapshot
    await service.undo_draft_snapshot(
        user_id=current_user.id,
        draft_id=draft_id,
    )
    # Verify disk files were reverted and refreshed on disk
    assert "\\begin{document}V1\\end{document}" in (ws_dir / "main.tex").read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_create_folder_on_existing_file_raises_value_error_and_returns_400(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
    workspace_tmp_dir: Path,
) -> None:
    """create_folder on an existing file raises ValueError and returns HTTP 400."""
    manager = WritingWorkspaceManager(base_dir=workspace_tmp_dir)
    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=current_user.id,
        title="Folder Collision Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    # 1. Direct manager call raises ValueError
    await manager.ensure_workspace(draft)
    manager.write_text_file(draft_id, "chapters/intro.tex", "% Intro")
    with pytest.raises(ValueError, match="already exists as a file"):
        manager.create_folder(draft_id, "chapters/intro.tex")

    # 2. REST API: create file via PUT, then POST /files/mkdir returns 400
    resp_put = await async_client.put(
        f"/api/v1/drafts/{draft_id}/files/content",
        headers=auth_headers,
        json={"path": "chapters/intro.tex", "content": "% Intro"},
    )
    assert resp_put.status_code == 200

    resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/files/mkdir",
        headers=auth_headers,
        json={"path": "chapters/intro.tex"},
    )
    assert resp.status_code == 400
    assert "already exists as a file" in resp.text


@pytest.mark.asyncio
async def test_delete_references_bib_clears_db_bib_content_and_prevents_resurrection(
    current_user: UserModel,
    db_session: AsyncSession,
    workspace_tmp_dir: Path,
) -> None:
    """Deleting references.bib clears draft.bib_content and increments version, preventing resurrection."""
    manager = WritingWorkspaceManager(base_dir=workspace_tmp_dir)
    service = DraftService(db=db_session, workspace_manager=manager)

    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=current_user.id,
        title="Bib Deletion Draft",
        content="\\documentclass{article}\\begin{document}Hello\\end{document}",
        bib_content="@article{sample2026, title={Sample Paper}}",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    # Hydrate workspace
    ws_dir = await manager.ensure_workspace(draft)
    bib_file = ws_dir / "references.bib"
    assert bib_file.exists()
    assert "@article{sample2026" in bib_file.read_text(encoding="utf-8")

    # Delete references.bib via draft_service
    res = await service.delete_workspace_entry(
        user_id=current_user.id,
        draft_id=draft_id,
        rel_path="references.bib",
    )
    assert res.get("deleted") is True
    assert not bib_file.exists()

    # Verify draft.bib_content was cleared in DB and version incremented
    await db_session.refresh(draft)
    assert draft.bib_content == ""
    assert draft.version == 2

    # Subsequent ensure_workspace must NOT resurrect deleted references.bib
    ws_dir_after = await manager.ensure_workspace(draft)
    bib_after = ws_dir_after / "references.bib"
    assert not bib_after.exists()


@pytest.mark.asyncio
async def test_delete_draft_cleans_up_workspace_directory_on_disk(
    current_user: UserModel,
    db_session: AsyncSession,
    workspace_tmp_dir: Path,
) -> None:
    """delete_draft removes the on-disk workspace directory."""
    manager = WritingWorkspaceManager(base_dir=workspace_tmp_dir)
    service = DraftService(db=db_session, workspace_manager=manager)

    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=current_user.id,
        title="Draft To Delete",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    ws_dir = await manager.ensure_workspace(draft)
    manager.write_text_file(draft_id, "chapters/sample.tex", "% sample")
    assert ws_dir.exists()
    assert (ws_dir / "chapters" / "sample.tex").exists()

    # Delete draft via draft_service
    deleted = await service.delete_draft(user_id=current_user.id, draft_id=draft_id)
    assert deleted is True

    # Verify workspace directory is completely removed
    assert not ws_dir.exists()


@pytest.mark.asyncio
async def test_moving_references_bib_into_folder_does_not_resurrect_duplicate_at_root(
    current_user: UserModel,
    db_session: AsyncSession,
    workspace_tmp_dir: Path,
) -> None:
    """Moving references.bib into a subfolder must not duplicate references.bib back at root."""
    manager = WritingWorkspaceManager(base_dir=workspace_tmp_dir)
    service = DraftService(db=db_session, workspace_manager=manager)

    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=current_user.id,
        title="Move Bib Draft",
        content="\\documentclass{article}\\begin{document}Hello\\end{document}",
        bib_content="@article{sample2026, title={Moved Bib}}",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    ws_dir = await manager.ensure_workspace(draft)
    assert (ws_dir / "references.bib").exists()

    await service.create_workspace_folder(
        user_id=current_user.id,
        draft_id=draft_id,
        rel_path="chapter",
    )
    await service.rename_workspace_entry(
        user_id=current_user.id,
        draft_id=draft_id,
        old_path="references.bib",
        new_path="chapter/references.bib",
    )

    entries = await service.list_workspace_files(user_id=current_user.id, draft_id=draft_id)
    paths = [e["path"] for e in entries]

    assert "chapter/references.bib" in paths
    assert "references.bib" not in paths
    assert not (ws_dir / "references.bib").exists()
    assert "@article{sample2026" in (ws_dir / "chapter" / "references.bib").read_text(
        encoding="utf-8"
    )

    await db_session.refresh(draft)
    assert draft.bib_content == ""


@pytest.mark.asyncio
async def test_upload_workspace_file_invalidates_stale_asset_cache(
    current_user: UserModel,
    db_session: AsyncSession,
    workspace_tmp_dir: Path,
) -> None:
    """Uploading over an existing path clears any stale _draft_assets_cache entry for that path."""
    from api.db.models.draft_asset import DraftAssetModel
    from api.services.draft_service import _draft_assets_cache

    manager = WritingWorkspaceManager(base_dir=workspace_tmp_dir)
    service = DraftService(db=db_session, workspace_manager=manager)

    draft_id = uuid4()
    draft = DraftModel(
        id=draft_id,
        user_id=current_user.id,
        title="Cache Invalidation Draft",
        content="\\documentclass{article}\\begin{document}Hello\\end{document}",
        bib_content="",
        version=1,
    )
    db_session.add(draft)

    stale_storage = workspace_tmp_dir / "legacy_stale_arch.png"
    stale_storage.write_bytes(b"OLD_STALE_PNG_BYTES")
    other_storage = workspace_tmp_dir / "legacy_other.png"
    other_storage.write_bytes(b"OTHER_PNG_BYTES")

    stale_row_id = uuid4()
    other_row_id = uuid4()
    db_session.add_all(
        [
            DraftAssetModel(
                id=stale_row_id,
                user_id=current_user.id,
                draft_id=draft_id,
                file_name="figures/arch.png",
                mime_type="image/png",
                byte_size=len(b"OLD_STALE_PNG_BYTES"),
                storage_path=str(stale_storage),
            ),
            DraftAssetModel(
                id=other_row_id,
                user_id=current_user.id,
                draft_id=draft_id,
                file_name="figures/other.png",
                mime_type="image/png",
                byte_size=len(b"OTHER_PNG_BYTES"),
                storage_path=str(other_storage),
            ),
        ]
    )
    await db_session.commit()

    _draft_assets_cache[draft_id] = [
        {
            "id": stale_row_id,
            "draft_id": draft_id,
            "asset_type": "image",
            "filename": "figures/arch.png",
            "file_size_bytes": len(b"OLD_STALE_PNG_BYTES"),
            "storage_path": str(stale_storage),
            "content": b"OLD_STALE_PNG_BYTES",
        },
        {
            "id": other_row_id,
            "draft_id": draft_id,
            "asset_type": "image",
            "filename": "figures/other.png",
            "file_size_bytes": len(b"OTHER_PNG_BYTES"),
            "storage_path": str(other_storage),
            "content": b"OTHER_PNG_BYTES",
        },
    ]

    try:
        new_bytes = b"\x89PNG\r\n\x1a\nFRESH_UPLOADED_PNG"
        uploaded = await service.upload_workspace_file(
            user_id=current_user.id,
            draft_id=draft_id,
            target_dir="figures",
            filename="arch.png",
            content_bytes=new_bytes,
        )
        assert any(item["path"] == "figures/arch.png" for item in uploaded)

        # Stale cache entry for figures/arch.png must be removed, while unrelated entry stays
        cached_filenames = [
            entry.get("filename") for entry in _draft_assets_cache.get(draft_id, [])
        ]
        assert "figures/arch.png" not in cached_filenames
        assert "figures/other.png" in cached_filenames

        # On-disk file must contain fresh bytes and survive subsequent ensure_workspace
        ws_dir = manager.get_workspace_dir(draft_id)
        assert (ws_dir / "figures" / "arch.png").read_bytes() == new_bytes
        refreshed_assets = await service._load_draft_assets(draft_id)
        assert all(a.get("filename") != "figures/arch.png" for a in refreshed_assets)
    finally:
        _draft_assets_cache.pop(draft_id, None)
