from uuid import uuid4

import pytest
from api.db.models import (
    DraftMessageModel,
    DraftModel,
    FolderModel,
    GraphMessageModel,
    ResearchSessionModel,
    UserModel,
)
from sqlalchemy import CheckConstraint, select
from sqlalchemy.ext.asyncio import AsyncSession


def test_research_session_workspace_constraints() -> None:
    table = ResearchSessionModel.__table__
    assert "workspace_type" in table.c
    assert "draft_id" in table.c
    assert "folder_id" in table.c
    checks = {c.name: c for c in table.constraints if isinstance(c, CheckConstraint)}
    assert "ck_research_sessions_workspace_type" in checks
    sql_text = str(checks["ck_research_sessions_workspace_type"].sqltext)
    for ws in ("reading", "writing", "graph"):
        assert ws in sql_text


def test_draft_and_graph_message_thread_fk_columns() -> None:
    assert "thread_id" in DraftMessageModel.__table__.c
    graph_table = GraphMessageModel.__table__
    assert graph_table.name == "graph_messages"
    for col in (
        "id",
        "user_id",
        "thread_id",
        "folder_id",
        "role",
        "content",
        "spotlight_data",
        "arxiv_candidates",
    ):
        assert col in graph_table.c


@pytest.mark.asyncio
async def test_omnichannel_thread_cascade_behavior(db_session: AsyncSession) -> None:
    user = UserModel(
        id=uuid4(),
        email=f"omni.{uuid4().hex[:6]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="Tester",
    )
    folder = FolderModel(id=uuid4(), user_id=user.id, name="Architecture")
    draft = DraftModel(id=uuid4(), user_id=user.id, title="Paper 1")
    db_session.add_all([user, folder, draft])
    await db_session.flush()

    draft_id = draft.id
    folder_id = folder.id

    w_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        title="Writing Thread",
        workspace_type="writing",
        draft_id=draft_id,
    )
    g_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        title="Graph Thread",
        workspace_type="graph",
        folder_id=folder_id,
    )
    db_session.add_all([w_thread, g_thread])
    await db_session.flush()

    w_msg = DraftMessageModel(
        user_id=user.id,
        draft_id=draft_id,
        thread_id=w_thread.id,
        role="user",
        content="Hello LaTeX",
    )
    g_msg = GraphMessageModel(
        user_id=user.id,
        thread_id=g_thread.id,
        folder_id=folder_id,
        role="assistant",
        content="Graph reply",
        spotlight_data={"node_ids": ["n1"]},
    )
    db_session.add_all([w_msg, g_msg])
    await db_session.flush()

    w_msg_id = w_msg.id
    g_msg_id = g_msg.id

    # Expire all objects to simulate cold-identity map state (without passive_deletes)
    db_session.expire_all()

    # Deleting writing thread leaves DraftModel intact and cascades w_msg
    await db_session.delete(w_thread)
    await db_session.flush()
    assert await db_session.get(DraftModel, draft_id) is not None
    rem_w = (
        await db_session.execute(select(DraftMessageModel).where(DraftMessageModel.id == w_msg_id))
    ).scalar_one_or_none()
    assert rem_w is None

    # Deleting graph thread leaves FolderModel intact and cascades g_msg
    await db_session.delete(g_thread)
    await db_session.flush()
    assert await db_session.get(FolderModel, folder_id) is not None
    rem_g = (
        await db_session.execute(select(GraphMessageModel).where(GraphMessageModel.id == g_msg_id))
    ).scalar_one_or_none()
    assert rem_g is None
