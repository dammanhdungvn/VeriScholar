"""Unit tests for GET /api/v1/sessions?document_id=<UUID> and SessionService.list_sessions filtering."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from api import app
from api.db.models.document import DocumentModel
from api.db.models.draft import DraftModel
from api.db.models.draft_message import DraftMessageModel
from api.db.models.folder import FolderModel
from api.db.models.graph_message import GraphMessageModel
from api.db.models.session import (
    ResearchSessionModel,
    SessionDocumentModel,
    SessionThreadModel,
    SessionTurnModel,
)
from api.db.models.user import UserModel
from api.db.session import get_db
from api.deps import get_current_user
from api.services.session_service import SessionService
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


class _AsyncSessionShim:
    """Minimal AsyncSession-compatible wrapper over an in-memory SQLite SQLAlchemy Session."""

    def __init__(self, sync_session: Session) -> None:
        self._session = sync_session

    async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
        return self._session.execute(statement, *args, **kwargs)

    def add(self, instance: Any) -> None:
        self._session.add(instance)

    def add_all(self, instances: Any) -> None:
        self._session.add_all(instances)

    async def delete(self, instance: Any) -> None:
        self._session.delete(instance)

    async def flush(self) -> None:
        self._session.flush()

    async def commit(self) -> None:
        self._session.commit()

    async def rollback(self) -> None:
        self._session.rollback()

    async def refresh(self, instance: Any) -> None:
        self._session.refresh(instance)


def _create_sqlite_test_env() -> tuple[Any, Session, _AsyncSessionShim]:
    engine = create_engine("sqlite:///:memory:", future=True)
    tables = [
        UserModel.__table__,
        FolderModel.__table__,
        DocumentModel.__table__,
        DraftModel.__table__,
        ResearchSessionModel.__table__,
        SessionThreadModel.__table__,
        SessionDocumentModel.__table__,
        SessionTurnModel.__table__,
        DraftMessageModel.__table__,
        GraphMessageModel.__table__,
    ]
    for tbl in tables:
        tbl.create(bind=engine, checkfirst=True)

    sync_session = Session(bind=engine, expire_on_commit=False)
    return engine, sync_session, _AsyncSessionShim(sync_session)


def _seed_user(sync_session: Session, email: str) -> UserModel:
    user = UserModel(
        id=uuid4(),
        email=email,
        full_name="Test Scholar",
        hashed_password="hashed_password_placeholder",
        is_active=True,
        role="researcher",
        institution="VeriScholar Lab",
        academic_rank="Researcher",
    )
    sync_session.add(user)
    sync_session.flush()
    return user


def _seed_document(sync_session: Session, user_id: Any, title: str) -> DocumentModel:
    doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename=f"{title.lower().replace(' ', '_')}.pdf",
        title=title,
        content_hash=uuid4().hex,
        file_size_bytes=1024,
        status="completed",
        stage="completed",
        progress=100,
    )
    sync_session.add(doc)
    sync_session.flush()
    return doc


def _seed_session(
    sync_session: Session,
    user_id: Any,
    title: str,
    documents: list[DocumentModel],
    *,
    is_archived: bool = False,
    updated_at: datetime | None = None,
) -> ResearchSessionModel:
    now = updated_at or datetime.now(UTC)
    session_model = ResearchSessionModel(
        id=uuid4(),
        user_id=user_id,
        title=title,
        active_document_id=documents[0].id if documents else None,
        is_archived=is_archived,
        workspace_type="reading",
        created_at=now,
        updated_at=now,
    )
    sync_session.add(session_model)
    sync_session.flush()

    for idx, doc in enumerate(documents):
        sync_session.add(
            SessionDocumentModel(
                session_id=session_model.id,
                document_id=doc.id,
                display_order=idx,
            )
        )
    sync_session.flush()
    return session_model


@pytest.mark.asyncio
async def test_list_sessions_filters_by_document_id_and_tenant() -> None:
    engine, sync_session, async_db = _create_sqlite_test_env()
    try:
        user_a = _seed_user(sync_session, "user_a@example.com")
        user_b = _seed_user(sync_session, "user_b@example.com")
        d1 = _seed_document(sync_session, user_a.id, "Attention Is All You Need")
        d2 = _seed_document(sync_session, user_a.id, "BERT Pretraining")

        t0 = datetime(2026, 11, 21, 8, 0, 0, tzinfo=UTC)
        s1 = _seed_session(sync_session, user_a.id, "User A - D1 Active", [d1], updated_at=t0)
        _seed_session(
            sync_session,
            user_a.id,
            "User A - D2 Active",
            [d2],
            updated_at=t0 + timedelta(minutes=1),
        )
        _seed_session(
            sync_session,
            user_a.id,
            "User A - D1 Archived",
            [d1],
            is_archived=True,
            updated_at=t0 + timedelta(minutes=2),
        )
        _seed_session(
            sync_session,
            user_b.id,
            "User B - D1 Foreign",
            [d1],
            updated_at=t0 + timedelta(minutes=3),
        )
        sync_session.commit()

        service = SessionService(db=async_db)  # type: ignore[arg-type]
        items, total = await service.list_sessions(user_id=user_a.id, document_id=d1.id)

        assert total == 1
        assert [item.id for item in items] == [s1.id]
    finally:
        sync_session.close()
        engine.dispose()


@pytest.mark.asyncio
async def test_list_sessions_without_document_id_behaves_identically() -> None:
    engine, sync_session, async_db = _create_sqlite_test_env()
    try:
        user_a = _seed_user(sync_session, "user_a_all@example.com")
        user_b = _seed_user(sync_session, "user_b_all@example.com")
        d1 = _seed_document(sync_session, user_a.id, "Paper One")
        d2 = _seed_document(sync_session, user_a.id, "Paper Two")

        t0 = datetime(2026, 11, 21, 8, 0, 0, tzinfo=UTC)
        s1 = _seed_session(sync_session, user_a.id, "Session 1", [d1], updated_at=t0)
        s2 = _seed_session(
            sync_session,
            user_a.id,
            "Session 2",
            [d2],
            updated_at=t0 + timedelta(minutes=5),
        )
        _seed_session(
            sync_session,
            user_a.id,
            "Session 3 Archived",
            [d1],
            is_archived=True,
            updated_at=t0 + timedelta(minutes=10),
        )
        _seed_session(
            sync_session,
            user_b.id,
            "Foreign Session",
            [d1],
            updated_at=t0 + timedelta(minutes=15),
        )
        sync_session.commit()

        service = SessionService(db=async_db)  # type: ignore[arg-type]
        items, total = await service.list_sessions(user_id=user_a.id, document_id=None)

        assert total == 2
        assert [item.id for item in items] == [s2.id, s1.id]
    finally:
        sync_session.close()
        engine.dispose()


@pytest.mark.asyncio
async def test_get_sessions_endpoint_forwards_document_id_query_param() -> None:
    engine, sync_session, async_db = _create_sqlite_test_env()
    try:
        user_a = _seed_user(sync_session, "endpoint_a@example.com")
        user_b = _seed_user(sync_session, "endpoint_b@example.com")
        d1 = _seed_document(sync_session, user_a.id, "Doc 1")
        d2 = _seed_document(sync_session, user_a.id, "Doc 2")

        t0 = datetime(2026, 11, 21, 9, 0, 0, tzinfo=UTC)
        s_older = _seed_session(sync_session, user_a.id, "Older D1 Chat", [d1], updated_at=t0)
        s_newer = _seed_session(
            sync_session,
            user_a.id,
            "Newer D1+D2 Chat",
            [d1, d2],
            updated_at=t0 + timedelta(minutes=10),
        )
        _seed_session(
            sync_session,
            user_a.id,
            "D2 Only Chat",
            [d2],
            updated_at=t0 + timedelta(minutes=20),
        )
        _seed_session(
            sync_session,
            user_b.id,
            "User B D1 Chat",
            [d1],
            updated_at=t0 + timedelta(minutes=30),
        )
        sync_session.commit()

        async def _override_get_db() -> AsyncGenerator[Any, None]:
            yield async_db

        async def _override_current_user() -> UserModel:
            return user_a

        app.dependency_overrides[get_db] = _override_get_db
        app.dependency_overrides[get_current_user] = _override_current_user

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get(f"/api/v1/sessions?document_id={d1.id}&per_page=5")

        assert res.status_code == 200
        body = res.json()
        assert body["meta"]["total"] == 2
        assert [item["id"] for item in body["data"]] == [str(s_newer.id), str(s_older.id)]
    finally:
        app.dependency_overrides.clear()
        sync_session.close()
        engine.dispose()


@pytest.mark.asyncio
async def test_remove_last_document_from_reading_session_returns_409() -> None:
    """Deleting the sole remaining paper from a reading session must be rejected with 409."""
    engine, sync_session, async_db = _create_sqlite_test_env()
    try:
        user = _seed_user(sync_session, "last-doc-guard@verischolar.test")
        d1 = _seed_document(sync_session, user.id, "Paper One")
        d2 = _seed_document(sync_session, user.id, "Paper Two")
        session_model = _seed_session(
            sync_session,
            user.id,
            "Two Paper Reading Session",
            [d1, d2],
        )
        sync_session.commit()

        async def _override_get_db() -> AsyncGenerator[Any, None]:
            yield async_db

        async def _override_current_user() -> UserModel:
            return user

        app.dependency_overrides[get_db] = _override_get_db
        app.dependency_overrides[get_current_user] = _override_current_user

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            first_res = await client.delete(
                f"/api/v1/sessions/{session_model.id}/documents/{d1.id}"
            )
            assert first_res.status_code == 204

            second_res = await client.delete(
                f"/api/v1/sessions/{session_model.id}/documents/{d2.id}"
            )
            assert second_res.status_code == 409
            error = second_res.json()["error"]
            assert error["code"] == "LAST_DOCUMENT_CANNOT_BE_REMOVED"
    finally:
        app.dependency_overrides.clear()
        sync_session.close()
        engine.dispose()
