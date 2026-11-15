"""Integration and contract tests for Draft Skills API:
GET /api/v1/drafts/{id}/skills
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.db.models.draft import DraftModel
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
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


@pytest.mark.asyncio
async def test_get_draft_skills_unauthorized(async_client: AsyncClient) -> None:
    """GET /api/v1/drafts/{id}/skills requires valid authentication."""
    random_id = uuid4()
    res = await async_client.get(f"/api/v1/drafts/{random_id}/skills")
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_get_draft_skills_not_found(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """GET /api/v1/drafts/{id}/skills returns 404 for nonexistent draft or unauthorized user."""
    random_id = uuid4()
    res = await async_client.get(f"/api/v1/drafts/{random_id}/skills", headers=auth_headers)
    assert res.status_code == 404
    data = res.json()
    assert data["error"]["code"] == "DRAFT_NOT_FOUND"


@pytest.mark.asyncio
async def test_get_draft_skills_success(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """GET /api/v1/drafts/{id}/skills returns built-in core and workflow skills."""
    draft = DraftModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Skills Test Draft",
        content="\\documentclass{article}\n\\begin{document}\nHello Skills\n\\end{document}",
        bib_content="",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    res = await async_client.get(f"/api/v1/drafts/{draft.id}/skills", headers=auth_headers)
    assert res.status_code == 200, res.text
    payload = res.json()
    assert "data" in payload
    skills = payload["data"]
    assert isinstance(skills, list)
    assert len(skills) >= 10

    commands = {s["command"] for s in skills}
    expected_workflow_commands = {
        "/brainstorming",
        "/writing-plans",
        "/systematic-debugging",
        "/verification",
        "/review",
        "/create-skill",
    }
    assert expected_workflow_commands.issubset(commands)

    # Core writing skills must be present with always_on=True
    core_names = {
        "academic_typography",
        "tables_and_figures",
        "bibtex_standard",
        "clsi_self_healing",
    }
    skills_by_name = {s["name"]: s for s in skills}
    for core in core_names:
        assert core in skills_by_name
        assert skills_by_name[core]["always_on"] is True
        assert skills_by_name[core]["source"] == "builtin"


@pytest.mark.asyncio
async def test_get_draft_skills_with_workspace_override(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """GET /api/v1/drafts/{id}/skills discovers custom skills in {workspace_dir}/.agents/skills/."""
    draft = DraftModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Workspace Skills Test Draft",
        content="\\documentclass{article}\n\\begin{document}\nCustom Skills\n\\end{document}",
        bib_content="",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    # Pre-populate workspace with custom skill
    ws_manager = WritingWorkspaceManager()
    ws_dir = ws_manager.get_workspace_dir(draft.id)
    custom_skill_dir = ws_dir / ".agents" / "skills" / "ieee_camera_ready"
    custom_skill_dir.mkdir(parents=True, exist_ok=True)
    (custom_skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: ieee_camera_ready\n"
        "command: /ieee-camera-ready\n"
        "description: Camera-ready IEEE preparation checklist.\n"
        "category: workspace\n"
        "always_on: false\n"
        "---\n"
        "# IEEE Camera-Ready\n"
        "Verify PDF eXpress compliance.\n",
        encoding="utf-8",
    )

    res = await async_client.get(f"/api/v1/drafts/{draft.id}/skills", headers=auth_headers)
    assert res.status_code == 200, res.text
    skills = res.json()["data"]

    custom_skill = next((s for s in skills if s["name"] == "ieee_camera_ready"), None)
    assert custom_skill is not None
    assert custom_skill["command"] == "/ieee-camera-ready"
    assert custom_skill["source"] == "workspace"
    assert custom_skill["description"] == "Camera-ready IEEE preparation checklist."
