"""Unit & integration tests ensuring synthetic `[Eval QC]` sessions never pollute user History."""

from __future__ import annotations

from uuid import uuid4

import pytest
from api.db.models.draft import DraftModel
from api.db.models.session import ResearchSessionModel
from api.db.models.user import UserModel
from api.services.draft_service import DraftService
from api.services.session_service import SessionService
from api.services.study_assistant_service import StudyAssistantService
from api.v1.endpoints.library import list_graph_threads
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_eval_qc_sessions_and_drafts_excluded_from_user_history_endpoints(
    db_session: AsyncSession,
) -> None:
    """Synthetic `[Eval QC]%` sessions/drafts are hidden from Graph, Study, Drafts, Recents, and Hub."""
    user = UserModel(
        id=uuid4(),
        email=f"eval-iso-{uuid4().hex[:8]}@verischolar.test",
        hashed_password="x",
        full_name="Isolation Researcher",
        is_verified=True,
    )
    db_session.add(user)
    await db_session.flush()

    real_graph = ResearchSessionModel(
        user_id=user.id,
        workspace_type="graph",
        title="Graph Chat — Transformer Lineage",
    )
    eval_graph = ResearchSessionModel(
        user_id=user.id,
        workspace_type="graph",
        title="[Eval QC] Graph Multi-Turn Memory (MEM-GRAPH-CHAIN)",
    )
    real_notes = ResearchSessionModel(
        user_id=user.id,
        workspace_type="notes",
        title="FlashAttention Study Synthesis",
    )
    eval_notes = ResearchSessionModel(
        user_id=user.id,
        workspace_type="notes",
        title="[Eval QC] Notes Dual-Layer Studio - NOTES-01",
    )
    real_draft = DraftModel(
        user_id=user.id,
        title="NeurIPS 2026 Camera Ready",
        content="\\section{Intro}",
    )
    eval_draft = DraftModel(
        user_id=user.id,
        title="[Eval QC] Writing Co-Author & Compile (WRITE-01)",
        content="\\section{Eval}",
    )
    db_session.add_all([real_graph, eval_graph, real_notes, eval_notes, real_draft, eval_draft])
    await db_session.flush()

    # 1. GET /api/v1/library/graph/threads excludes [Eval QC]%
    graph_env = await list_graph_threads(
        folder_id=None,
        current_user=user,
        db=db_session,
    )
    graph_titles = [item.title for item in graph_env.data]
    assert "Graph Chat — Transformer Lineage" in graph_titles
    assert all(not t.startswith("[Eval QC]") for t in graph_titles)

    # 2. StudyAssistantService.list_threads excludes [Eval QC]%
    study_svc = StudyAssistantService(db_session)
    study_threads = await study_svc.list_threads(user_id=user.id)
    study_titles = [t.title for t in study_threads]
    assert "FlashAttention Study Synthesis" in study_titles
    assert all(not t.startswith("[Eval QC]") for t in study_titles)

    # 3. SessionService.list_sessions & get_sessions_hub exclude [Eval QC]%
    session_svc = SessionService(db_session)
    listed, _ = await session_svc.list_sessions(
        user_id=user.id,
        workspace_type="graph",
        top_level_only=False,
    )
    assert any(s.title == "Graph Chat — Transformer Lineage" for s in listed)
    assert all(not s.title.startswith("[Eval QC]") for s in listed)

    hub_items, _ = await session_svc.list_sessions_hub(user_id=user.id)
    all_hub_thread_titles = [th.title for proj in hub_items for th in proj.threads]
    assert all(not t.startswith("[Eval QC]") for t in all_hub_thread_titles)

    # 4. DraftService.list_drafts excludes [Eval QC]%
    draft_svc = DraftService(db_session)
    drafts, _ = await draft_svc.list_drafts(user_id=user.id)
    draft_titles = [d.title for d in drafts]
    assert "NeurIPS 2026 Camera Ready" in draft_titles
    assert all(not t.startswith("[Eval QC]") for t in draft_titles)
