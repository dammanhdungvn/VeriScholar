"""TDD tests for Wave 4.5 Task 3: Backend Empty-Thread Reuse Guard."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.db.models.session import (
    ResearchSessionModel,
    SessionThreadModel,
    SessionTurnModel,
)
from api.db.models.study import StudyMessageModel
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
from api.services.session_service import SessionService
from api.services.study_assistant_service import StudyAssistantService
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    """Resolve UserModel for the default authenticated test user."""
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user = await db_session.get(UserModel, UUID(claims["sub"]))
    assert user is not None
    return user


@pytest.mark.asyncio
async def test_reading_create_thread_reuses_existing_empty_placeholder_thread(
    db_session: AsyncSession,
    current_user: UserModel,
) -> None:
    """Calling SessionService.create_thread twice with 0 turns reuses the empty placeholder thread."""
    svc = SessionService(db=db_session)
    session = await svc.create_session(
        user_id=current_user.id,
        title="Empty Thread Reuse Reading Project",
        workspace_type="reading",
    )

    first = await svc.create_thread(session.id, current_user.id)
    second = await svc.create_thread(session.id, current_user.id)
    third_blank = await svc.create_thread(session.id, current_user.id, title="   ")
    fourth_placeholder = await svc.create_thread(session.id, current_user.id, title="New Chat")

    assert second.id == first.id
    assert third_blank.id == first.id
    assert fourth_placeholder.id == first.id
    assert second.updated_at >= first.updated_at

    rows_after_reuse = list(
        (
            await db_session.execute(
                select(SessionThreadModel).where(
                    SessionThreadModel.session_id == session.id,
                    SessionThreadModel.user_id == current_user.id,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows_after_reuse) == 1

    # Once thread 1 has >= 1 turn, create_thread creates a distinct thread 2
    db_session.add(
        SessionTurnModel(
            id=uuid4(),
            user_id=current_user.id,
            session_id=session.id,
            thread_id=first.id,
            question="What is the time complexity of self-attention?",
            answer="Self-attention scales as O(n^2 d) in sequence length n.",
            citations=[],
            created_at=datetime.now(UTC),
        )
    )
    await db_session.commit()

    distinct_thread = await svc.create_thread(session.id, current_user.id)
    assert distinct_thread.id != first.id

    rows_after_turn = list(
        (
            await db_session.execute(
                select(SessionThreadModel).where(
                    SessionThreadModel.session_id == session.id,
                    SessionThreadModel.user_id == current_user.id,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows_after_turn) == 2

    # Even while distinct_thread is an empty placeholder, an explicit custom title creates a new row
    custom_thread = await svc.create_thread(
        session.id,
        current_user.id,
        title="Ablation Analysis",
    )
    assert custom_thread.id not in {first.id, distinct_thread.id}
    assert custom_thread.title == "Ablation Analysis"

    rows_after_custom = list(
        (
            await db_session.execute(
                select(SessionThreadModel).where(
                    SessionThreadModel.session_id == session.id,
                    SessionThreadModel.user_id == current_user.id,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows_after_custom) == 3


@pytest.mark.asyncio
async def test_study_create_thread_reuses_existing_empty_placeholder_thread(
    db_session: AsyncSession,
    current_user: UserModel,
) -> None:
    """Calling StudyAssistantService.create_thread twice with 0 messages reuses the empty thread."""
    svc = StudyAssistantService(db=db_session)

    first = await svc.create_thread(user_id=current_user.id)
    second = await svc.create_thread(user_id=current_user.id)
    third_blank = await svc.create_thread(user_id=current_user.id, title="  ")
    fourth_placeholder = await svc.create_thread(user_id=current_user.id, title="New Study Chat")

    assert second.id == first.id
    assert third_blank.id == first.id
    assert fourth_placeholder.id == first.id
    assert second.updated_at >= first.updated_at

    rows_after_reuse = list(
        (
            await db_session.execute(
                select(ResearchSessionModel).where(
                    ResearchSessionModel.user_id == current_user.id,
                    ResearchSessionModel.workspace_type == "notes",
                    ResearchSessionModel.is_archived.is_(False),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows_after_reuse) == 1

    # Once thread 1 has >= 1 message, create_thread creates a distinct thread 2
    now = datetime.now(UTC)
    db_session.add(
        StudyMessageModel(
            id=uuid4(),
            user_id=current_user.id,
            thread_id=first.id,
            role="user",
            content="Synthesize my attention notes into an 80/20 study guide.",
            selected_note_ids=[],
            source_attributions=[],
            follow_up_suggestions=[],
            created_at=now,
            updated_at=now,
        )
    )
    await db_session.commit()

    distinct_thread = await svc.create_thread(user_id=current_user.id)
    assert distinct_thread.id != first.id

    rows_after_msg = list(
        (
            await db_session.execute(
                select(ResearchSessionModel).where(
                    ResearchSessionModel.user_id == current_user.id,
                    ResearchSessionModel.workspace_type == "notes",
                    ResearchSessionModel.is_archived.is_(False),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows_after_msg) == 2

    # Even while distinct_thread is an empty placeholder, an explicit custom title creates a new row
    custom_thread = await svc.create_thread(
        user_id=current_user.id,
        title="Ablation Analysis",
    )
    assert custom_thread.id not in {first.id, distinct_thread.id}
    assert custom_thread.title == "Ablation Analysis"

    rows_after_custom = list(
        (
            await db_session.execute(
                select(ResearchSessionModel).where(
                    ResearchSessionModel.user_id == current_user.id,
                    ResearchSessionModel.workspace_type == "notes",
                    ResearchSessionModel.is_archived.is_(False),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows_after_custom) == 3
