"""Unit tests for unified cross-workspace feedback API, DB persistence, and ZDR-safe Langfuse scoring."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from api import app
from api.db.models.assistant_message_feedback import AssistantMessageFeedbackModel
from api.db.models.draft import DraftModel
from api.db.models.draft_message import DraftMessageModel
from api.db.models.folder import FolderModel
from api.db.models.graph_message import GraphMessageModel
from api.db.models.session import ResearchSessionModel, SessionTurnModel
from api.db.models.user import UserModel
from api.db.session import get_db
from api.deps import get_ai_tracing_service, get_current_user
from api.services.ai_tracing_service import AITracingService
from api.services.feedback_service import (
    NEGATIVE_CATEGORIES,
    POSITIVE_CATEGORIES,
    FeedbackService,
    FeedbackSummary,
)
from httpx import ASGITransport, AsyncClient
from langfuse import Langfuse
from langfuse.api.client import LangfuseAPI
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session


class _AsyncNestedTxShim:
    """Async context manager delegating to SQLAlchemy Session.begin_nested()."""

    def __init__(self, sync_session: Session) -> None:
        self._ctx = sync_session.begin_nested()

    async def __aenter__(self) -> Any:
        return self._ctx.__enter__()

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> Any:
        return self._ctx.__exit__(exc_type, exc, tb)


class _AsyncSessionShim:
    """Minimal AsyncSession-compatible wrapper over an in-memory SQLite SQLAlchemy Session."""

    def __init__(self, sync_session: Session) -> None:
        self._session = sync_session

    def begin_nested(self) -> _AsyncNestedTxShim:
        return _AsyncNestedTxShim(self._session)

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


def _create_sqlite_test_env() -> tuple[Any, Session, _AsyncSessionShim, list[str]]:
    """Create an isolated in-memory SQLite database with the tables required for feedback tests."""
    engine = create_engine("sqlite:///:memory:", future=True)
    executed_sql: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def _record_sql(_conn: Any, _cursor: Any, statement: str, *_args: Any) -> None:
        executed_sql.append(statement)

    # Create only the tables needed for cross-workspace feedback (SQLite-compatible)
    tables = [
        UserModel.__table__,
        FolderModel.__table__,
        ResearchSessionModel.__table__,
        DraftModel.__table__,
        SessionTurnModel.__table__,
        GraphMessageModel.__table__,
        DraftMessageModel.__table__,
        AssistantMessageFeedbackModel.__table__,
    ]
    for tbl in tables:
        tbl.create(bind=engine, checkfirst=True)

    sync_session = Session(bind=engine, expire_on_commit=False)
    return engine, sync_session, _AsyncSessionShim(sync_session), executed_sql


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
        is_verified=True,
    )
    sync_session.add(user)
    sync_session.flush()
    return user


def _seed_targets_for_user(
    sync_session: Session,
    owner: UserModel,
) -> dict[str, Any]:
    """Seed reading session turn, graph assistant/user messages, and draft assistant/user messages."""
    reading_session = ResearchSessionModel(
        id=uuid4(),
        user_id=owner.id,
        title="Reading Session",
        workspace_type="reading",
    )
    graph_session = ResearchSessionModel(
        id=uuid4(),
        user_id=owner.id,
        title="Graph Session",
        workspace_type="graph",
    )
    writing_session = ResearchSessionModel(
        id=uuid4(),
        user_id=owner.id,
        title="Writing Session",
        workspace_type="writing",
    )
    draft = DraftModel(
        id=uuid4(),
        user_id=owner.id,
        source_session_id=reading_session.id,
        title="Paper Draft",
        content="\\section{Intro}",
    )
    sync_session.add_all([reading_session, graph_session, writing_session, draft])
    sync_session.flush()

    session_turn = SessionTurnModel(
        id=uuid4(),
        user_id=owner.id,
        session_id=reading_session.id,
        question="What is FlashAttention?",
        answer="FlashAttention is an IO-aware exact attention algorithm.",
        citations=[],
        trace_id="trace-reading-1",
    )
    graph_assistant = GraphMessageModel(
        id=uuid4(),
        user_id=owner.id,
        thread_id=graph_session.id,
        role="assistant",
        content="Here is the citation trajectory.",
        trace_id="trace-graph-1",
    )
    graph_user = GraphMessageModel(
        id=uuid4(),
        user_id=owner.id,
        thread_id=graph_session.id,
        role="user",
        content="Show me the citation trajectory.",
    )
    draft_assistant = DraftMessageModel(
        id=uuid4(),
        user_id=owner.id,
        draft_id=draft.id,
        thread_id=writing_session.id,
        role="assistant",
        content="I updated the introduction section.",
        trace_id="trace-writing-1",
    )
    draft_user = DraftMessageModel(
        id=uuid4(),
        user_id=owner.id,
        draft_id=draft.id,
        thread_id=writing_session.id,
        role="user",
        content="Please tighten the introduction.",
    )
    sync_session.add_all([session_turn, graph_assistant, graph_user, draft_assistant, draft_user])
    sync_session.commit()
    return {
        "reading_session": reading_session,
        "graph_session": graph_session,
        "writing_session": writing_session,
        "draft": draft,
        "session_turn": session_turn,
        "graph_assistant": graph_assistant,
        "graph_user": graph_user,
        "draft_assistant": draft_assistant,
        "draft_user": draft_user,
    }


def test_record_score_zdr_preserves_safe_enum_metadata_omits_free_text_details_and_uses_deterministic_score_id() -> (
    None
):
    """Under mask_input_output=True, safe enum metadata stays unmasked, comment is omitted, and deterministic score_id is passed."""
    # 1. Verify against real Langfuse 5.0.1 client signature (`score_id` parameter)
    mock_client = MagicMock(spec=Langfuse)
    service = AITracingService(enabled=False, mask_input_output=True)
    service.client = mock_client

    ok = service.record_score(
        name="user_feedback",
        value=0.0,
        trace_id="tr-1",
        session_id="s-1",
        score_id="feedback:u1:t1",
        comment="Secret draft text",
        metadata={
            "rating": "negative",
            "category": "incorrect_information",
            "workspace_type": "writing",
            "target_type": "draft_message",
            "free_text": "Private unpublished manuscript snippet",
        },
        unmask_metadata_keys={"rating", "category", "workspace_type", "target_type"},
        omit_comment_under_zdr=True,
    )

    assert ok is True
    mock_client.create_score.assert_called_once()
    kwargs = mock_client.create_score.call_args.kwargs
    assert kwargs.get("score_id") == "feedback:u1:t1"
    assert kwargs["name"] == "user_feedback"
    assert kwargs["value"] == 0.0
    assert kwargs["trace_id"] == "tr-1"
    assert kwargs["session_id"] is None  # Langfuse API forbids sending both traceId and sessionId
    assert kwargs["comment"] is None
    assert kwargs["metadata"]["rating"] == "negative"
    assert kwargs["metadata"]["category"] == "incorrect_information"
    assert kwargs["metadata"]["workspace_type"] == "writing"
    assert kwargs["metadata"]["target_type"] == "draft_message"
    assert "Private unpublished manuscript snippet" not in str(kwargs["metadata"]["free_text"])
    assert str(kwargs["metadata"]["free_text"]).startswith("[MASKED_DATA:")

    # 2. Verify legacy client whose create_score takes `id=` instead of `score_id=`
    legacy_calls: list[dict[str, Any]] = []

    class _LegacyLangfuseClient:
        def create_score(
            self,
            *,
            id: str | None = None,
            name: str,
            value: float,
            trace_id: str | None = None,
            session_id: str | None = None,
            comment: str | None = None,
            metadata: dict[str, Any] | None = None,
        ) -> None:
            legacy_calls.append(
                {
                    "id": id,
                    "name": name,
                    "value": value,
                    "trace_id": trace_id,
                    "session_id": session_id,
                    "comment": comment,
                    "metadata": metadata,
                }
            )

    service.client = _LegacyLangfuseClient()
    ok_legacy = service.record_score(
        name="user_feedback",
        value=1.0,
        trace_id="tr-2",
        session_id="s-2",
        score_id="feedback:u1:t2",
        comment="Secret text",
        metadata={"rating": "positive", "category": "helpful_response"},
        unmask_metadata_keys={"rating", "category"},
        omit_comment_under_zdr=True,
    )
    assert ok_legacy is True
    assert len(legacy_calls) == 1
    assert legacy_calls[0]["id"] == "feedback:u1:t2"
    assert legacy_calls[0]["comment"] is None
    assert legacy_calls[0]["metadata"]["category"] == "helpful_response"


def test_delete_score_calls_langfuse_and_swallows_errors() -> None:
    """delete_score dispatches to Langfuse v5 api.scores.delete, legacy api.score_v_2.delete, or delete_score, and swallows exceptions."""
    service = AITracingService(enabled=False)

    # 0. No client -> False cleanly
    assert service.delete_score("feedback:u1:t1") is False

    # 1. Real Langfuse 5.0.1 SDK shape: client.api.scores.delete(score_id)
    v5_client = MagicMock(spec=Langfuse)
    v5_api = MagicMock(spec=LangfuseAPI)
    v5_api.scores = MagicMock()
    v5_client.api = v5_api
    service.client = v5_client

    assert service.delete_score("feedback:u1:t1") is True
    v5_api.scores.delete.assert_called_once_with("feedback:u1:t1")

    v5_api.scores.delete.side_effect = RuntimeError("Langfuse 503 unavailable")
    assert service.delete_score("feedback:u1:t1") is False

    # 2. Legacy v2/v3 SDK shape: client.api.score_v_2.delete(score_id)
    v2_delete = MagicMock()
    service.client = SimpleNamespace(
        api=SimpleNamespace(score_v_2=SimpleNamespace(delete=v2_delete))
    )
    assert service.delete_score("feedback:u1:t2") is True
    v2_delete.assert_called_once_with("feedback:u1:t2")

    v2_delete.side_effect = ValueError("network error")
    assert service.delete_score("feedback:u1:t2") is False

    # 3. Direct client.delete_score(score_id) shape
    direct_delete = MagicMock()
    service.client = SimpleNamespace(delete_score=direct_delete)
    assert service.delete_score("feedback:u1:t3") is True
    direct_delete.assert_called_once_with("feedback:u1:t3")

    direct_delete.side_effect = RuntimeError("timeout")
    assert service.delete_score("feedback:u1:t3") is False


@pytest.mark.asyncio
async def test_upsert_feedback_validates_category_rating_mismatch_returns_422() -> None:
    """Mismatched positive/negative category-rating pairs and invalid target types return HTTP 422."""
    assert POSITIVE_CATEGORIES == {
        "helpful_response",
        "accurate_information",
        "comprehensive_answer",
        "well_formatted",
    }
    assert NEGATIVE_CATEGORIES == {
        "incorrect_information",
        "unhelpful_response",
        "incomplete_answer",
        "inappropriate_content",
        "poor_formatting",
    }

    engine, sync_session, async_db, _ = _create_sqlite_test_env()
    owner = _seed_user(sync_session, "owner.val@verischolar.org")
    targets = _seed_targets_for_user(sync_session, owner)
    mock_tracing = MagicMock(spec=AITracingService)

    async def _override_db() -> AsyncGenerator[Any, None]:
        yield async_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: owner
    app.dependency_overrides[get_ai_tracing_service] = lambda: mock_tracing
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            res_pos_mismatch = await client.put(
                f"/api/v1/feedback/session_turn/{targets['session_turn'].id}",
                json={"rating": "positive", "category": "incorrect_information"},
            )
            assert res_pos_mismatch.status_code == 422

            res_neg_mismatch = await client.put(
                f"/api/v1/feedback/graph_message/{targets['graph_assistant'].id}",
                json={"rating": "negative", "category": "helpful_response"},
            )
            assert res_neg_mismatch.status_code == 422

            res_invalid_target = await client.put(
                f"/api/v1/feedback/invalid_type/{uuid4()}",
                json={"rating": "positive", "category": "helpful_response"},
            )
            assert res_invalid_target.status_code == 422

        mock_tracing.record_score.assert_not_called()
    finally:
        app.dependency_overrides.clear()
        sync_session.close()
        engine.dispose()


@pytest.mark.asyncio
async def test_feedback_ownership_enforced_across_all_three_target_types() -> None:
    """Foreign users and user-role messages receive 404; owner upserts keep 1 DB row and reuse deterministic score_id."""
    engine, sync_session, async_db, _ = _create_sqlite_test_env()
    owner = _seed_user(sync_session, "owner.iso@verischolar.org")
    foreign = _seed_user(sync_session, "foreign.iso@verischolar.org")
    targets = _seed_targets_for_user(sync_session, owner)
    mock_tracing = MagicMock(spec=AITracingService)
    mock_tracing.record_score.return_value = True

    active_user: dict[str, UserModel] = {"user": owner}

    async def _override_db() -> AsyncGenerator[Any, None]:
        yield async_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_ai_tracing_service] = lambda: mock_tracing
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            target_cases = [
                (
                    "session_turn",
                    targets["session_turn"].id,
                    None,
                    "reading",
                    "trace-reading-1",
                ),
                (
                    "graph_message",
                    targets["graph_assistant"].id,
                    targets["graph_user"].id,
                    "graph",
                    "trace-graph-1",
                ),
                (
                    "draft_message",
                    targets["draft_assistant"].id,
                    targets["draft_user"].id,
                    "writing",
                    "trace-writing-1",
                ),
            ]

            for (
                target_type,
                assistant_id,
                user_role_id,
                expected_ws,
                expected_trace,
            ) in target_cases:
                # 1. Foreign user receives 404 (no leak)
                active_user["user"] = foreign
                res_foreign = await client.put(
                    f"/api/v1/feedback/{target_type}/{assistant_id}",
                    json={"rating": "positive", "category": "helpful_response"},
                )
                assert res_foreign.status_code == 404, (
                    f"Expected 404 for foreign user on {target_type}, got {res_foreign.status_code}"
                )

                # 2. Owner targeting user-role message receives 404
                active_user["user"] = owner
                if user_role_id is not None:
                    res_user_msg = await client.put(
                        f"/api/v1/feedback/{target_type}/{user_role_id}",
                        json={"rating": "positive", "category": "helpful_response"},
                    )
                    assert res_user_msg.status_code == 404, (
                        f"Expected 404 for user-role {target_type}, got {res_user_msg.status_code}"
                    )

                # 3. Owner first upsert -> 200
                mock_tracing.record_score.reset_mock()
                res_first = await client.put(
                    f"/api/v1/feedback/{target_type}/{assistant_id}",
                    json={
                        "rating": "positive",
                        "category": "accurate_information",
                        "details": "Clear citation.",
                    },
                )
                assert res_first.status_code == 200, res_first.text
                body_first = res_first.json()
                data_first = body_first.get("data", body_first)
                assert data_first["rating"] == "positive"
                assert data_first["category"] == "accurate_information"
                assert data_first["details"] == "Clear citation."
                assert "updated_at" in data_first

                # 4. Owner second upsert -> 200, still 1 DB row, reuses deterministic score_id
                res_second = await client.put(
                    f"/api/v1/feedback/{target_type}/{assistant_id}",
                    json={
                        "rating": "negative",
                        "category": "incomplete_answer",
                        "details": "Missing theorem proof.",
                    },
                )
                assert res_second.status_code == 200, res_second.text
                body_second = res_second.json()
                data_second = body_second.get("data", body_second)
                assert data_second["rating"] == "negative"
                assert data_second["category"] == "incomplete_answer"
                assert data_second["details"] == "Missing theorem proof."

                rows = (
                    sync_session.execute(
                        select(AssistantMessageFeedbackModel).where(
                            AssistantMessageFeedbackModel.user_id == owner.id,
                            AssistantMessageFeedbackModel.target_type == target_type,
                            AssistantMessageFeedbackModel.target_id == assistant_id,
                        )
                    )
                    .scalars()
                    .all()
                )
                assert len(rows) == 1
                assert rows[0].rating == "negative"
                assert rows[0].category == "incomplete_answer"
                assert rows[0].trace_id == expected_trace

                expected_score_id = f"feedback:{owner.id}:{assistant_id}"
                assert mock_tracing.record_score.call_count == 2
                first_call = mock_tracing.record_score.call_args_list[0].kwargs
                second_call = mock_tracing.record_score.call_args_list[1].kwargs
                assert first_call["score_id"] == expected_score_id
                assert second_call["score_id"] == expected_score_id
                assert first_call["value"] == 1.0
                assert second_call["value"] == 0.0
                assert second_call["trace_id"] == expected_trace
                assert second_call["metadata"]["workspace_type"] == expected_ws
                assert second_call["metadata"]["target_type"] == target_type
                assert second_call["unmask_metadata_keys"] == {
                    "rating",
                    "category",
                    "workspace_type",
                    "target_type",
                }
                assert second_call["omit_comment_under_zdr"] is True
    finally:
        app.dependency_overrides.clear()
        sync_session.close()
        engine.dispose()


@pytest.mark.asyncio
async def test_delete_feedback_removes_row_and_deletes_langfuse_score() -> None:
    """DELETE /api/v1/feedback/draft_message/{id} removes DB row, calls delete_score, and is idempotent."""
    engine, sync_session, async_db, _ = _create_sqlite_test_env()
    owner = _seed_user(sync_session, "owner.del@verischolar.org")
    foreign = _seed_user(sync_session, "foreign.del@verischolar.org")
    targets = _seed_targets_for_user(sync_session, owner)
    draft_msg_id = targets["draft_assistant"].id
    mock_tracing = MagicMock(spec=AITracingService)
    mock_tracing.record_score.return_value = True
    mock_tracing.delete_score.return_value = True

    active_user: dict[str, UserModel] = {"user": owner}

    async def _override_db() -> AsyncGenerator[Any, None]:
        yield async_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_ai_tracing_service] = lambda: mock_tracing
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            put_res = await client.put(
                f"/api/v1/feedback/draft_message/{draft_msg_id}",
                json={"rating": "positive", "category": "well_formatted"},
            )
            assert put_res.status_code == 200

            # Foreign user cannot delete owner's feedback
            active_user["user"] = foreign
            foreign_del = await client.delete(f"/api/v1/feedback/draft_message/{draft_msg_id}")
            assert foreign_del.status_code == 404

            # Owner first DELETE removes row and deletes Langfuse score
            active_user["user"] = owner
            del_first = await client.delete(f"/api/v1/feedback/draft_message/{draft_msg_id}")
            assert del_first.status_code in (200, 204)

            remaining = (
                sync_session.execute(
                    select(AssistantMessageFeedbackModel).where(
                        AssistantMessageFeedbackModel.user_id == owner.id,
                        AssistantMessageFeedbackModel.target_id == draft_msg_id,
                    )
                )
                .scalars()
                .all()
            )
            assert remaining == []
            mock_tracing.delete_score.assert_called_with(f"feedback:{owner.id}:{draft_msg_id}")

            # Owner second DELETE is idempotent
            del_second = await client.delete(f"/api/v1/feedback/draft_message/{draft_msg_id}")
            assert del_second.status_code in (200, 204)
    finally:
        app.dependency_overrides.clear()
        sync_session.close()
        engine.dispose()


@pytest.mark.asyncio
async def test_get_feedback_map_batch_fetches_in_single_query() -> None:
    """get_feedback_map issues exactly one IN (...) query scoped strictly to user_id and target_type."""
    engine, sync_session, async_db, executed_sql = _create_sqlite_test_env()
    owner = _seed_user(sync_session, "owner.batch@verischolar.org")
    other = _seed_user(sync_session, "other.batch@verischolar.org")

    t1, t2, t3_unrated, t_other_type = uuid4(), uuid4(), uuid4(), uuid4()
    now = datetime.now(UTC)
    sync_session.add_all(
        [
            AssistantMessageFeedbackModel(
                id=uuid4(),
                user_id=owner.id,
                target_type="session_turn",
                target_id=t1,
                rating="positive",
                category="helpful_response",
                details="Great explanation",
                created_at=now,
                updated_at=now,
            ),
            AssistantMessageFeedbackModel(
                id=uuid4(),
                user_id=owner.id,
                target_type="session_turn",
                target_id=t2,
                rating="negative",
                category="poor_formatting",
                details=None,
                created_at=now,
                updated_at=now,
            ),
            # Different user for same target_id -> must NOT appear
            AssistantMessageFeedbackModel(
                id=uuid4(),
                user_id=other.id,
                target_type="session_turn",
                target_id=t3_unrated,
                rating="positive",
                category="accurate_information",
                created_at=now,
                updated_at=now,
            ),
            # Same user, different target_type -> must NOT appear
            AssistantMessageFeedbackModel(
                id=uuid4(),
                user_id=owner.id,
                target_type="graph_message",
                target_id=t_other_type,
                rating="positive",
                category="comprehensive_answer",
                created_at=now,
                updated_at=now,
            ),
        ]
    )
    sync_session.commit()

    try:
        # Empty list executes zero queries
        executed_sql.clear()
        empty_map = await FeedbackService.get_feedback_map(async_db, owner.id, "session_turn", [])
        assert empty_map == {}
        assert len(executed_sql) == 0

        # Non-empty list executes exactly ONE SQL query with IN (...)
        executed_sql.clear()
        fb_map = await FeedbackService.get_feedback_map(
            async_db,
            owner.id,
            "session_turn",
            [t1, t2, t3_unrated, t_other_type],
        )
        assert len(executed_sql) == 1
        assert "IN (" in executed_sql[0].upper()

        assert set(fb_map.keys()) == {t1, t2}
        assert isinstance(fb_map[t1], FeedbackSummary)
        assert fb_map[t1].rating == "positive"
        assert fb_map[t1].category == "helpful_response"
        assert fb_map[t1].details == "Great explanation"
        assert isinstance(fb_map[t2], FeedbackSummary)
        assert fb_map[t2].rating == "negative"
        assert fb_map[t2].category == "poor_formatting"
        assert fb_map[t2].details is None
        assert t3_unrated not in fb_map
        assert t_other_type not in fb_map
    finally:
        sync_session.close()
        engine.dispose()


@pytest.mark.asyncio
async def test_upsert_feedback_recovers_from_concurrent_insert_integrity_error() -> None:
    """Concurrent PUT race causing IntegrityError on INSERT recovers via savepoint re-query and UPDATE (200)."""
    engine, sync_session, async_db, _ = _create_sqlite_test_env()
    owner = _seed_user(sync_session, "owner.race@verischolar.org")
    targets = _seed_targets_for_user(sync_session, owner)
    turn_id = targets["session_turn"].id
    mock_tracing = MagicMock(spec=AITracingService)
    mock_tracing.record_score.return_value = True

    # Pre-seed an existing row (as if a concurrent PUT committed right after our initial SELECT)
    now = datetime.now(UTC)
    sync_session.add(
        AssistantMessageFeedbackModel(
            id=uuid4(),
            user_id=owner.id,
            target_type="session_turn",
            target_id=turn_id,
            session_id=targets["reading_session"].id,
            rating="positive",
            category="helpful_response",
            details="First writer won insert",
            trace_id="trace-reading-1",
            created_at=now,
            updated_at=now,
        )
    )
    sync_session.commit()

    # Intercept ONLY the first SELECT on assistant_message_feedbacks to return None (simulating race window)
    original_execute = async_db.execute
    missed_first_lookup = {"done": False}

    class _EmptyScalarResult:
        def scalar_one_or_none(self) -> None:
            return None

    async def _racing_execute(statement: Any, *args: Any, **kwargs: Any) -> Any:
        sql_text = str(statement)
        if not missed_first_lookup["done"] and "assistant_message_feedbacks" in sql_text:
            missed_first_lookup["done"] = True
            return _EmptyScalarResult()
        return await original_execute(statement, *args, **kwargs)

    async_db.execute = _racing_execute  # type: ignore[method-assign]

    async def _override_db() -> AsyncGenerator[Any, None]:
        yield async_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: owner
    app.dependency_overrides[get_ai_tracing_service] = lambda: mock_tracing
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            res = await client.put(
                f"/api/v1/feedback/session_turn/{turn_id}",
                json={
                    "rating": "negative",
                    "category": "incomplete_answer",
                    "details": "Second writer wins update cleanly",
                },
            )
            assert res.status_code == 200, res.text
            data = res.json()["data"]
            assert data["rating"] == "negative"
            assert data["category"] == "incomplete_answer"
            assert data["details"] == "Second writer wins update cleanly"

        rows = (
            sync_session.execute(
                select(AssistantMessageFeedbackModel).where(
                    AssistantMessageFeedbackModel.user_id == owner.id,
                    AssistantMessageFeedbackModel.target_type == "session_turn",
                    AssistantMessageFeedbackModel.target_id == turn_id,
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 1
        assert rows[0].rating == "negative"
        assert rows[0].category == "incomplete_answer"
        assert rows[0].details == "Second writer wins update cleanly"
        mock_tracing.record_score.assert_called_once()
        assert mock_tracing.record_score.call_args.kwargs["score_id"] == (
            f"feedback:{owner.id}:{turn_id}"
        )
    finally:
        app.dependency_overrides.clear()
        sync_session.close()
        engine.dispose()
