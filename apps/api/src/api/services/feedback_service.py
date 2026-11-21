"""Unified cross-workspace feedback service and schemas."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

import structlog
from api.db.models.assistant_message_feedback import AssistantMessageFeedbackModel
from api.db.models.draft import DraftModel
from api.db.models.draft_message import DraftMessageModel
from api.db.models.graph_message import GraphMessageModel
from api.db.models.session import ResearchSessionModel, SessionTurnModel
from api.services.ai_tracing_service import AITracingService, scrub_sensitive_text
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.feedback")

FeedbackTargetType = Literal["session_turn", "graph_message", "draft_message"]
FeedbackRating = Literal["positive", "negative"]

POSITIVE_CATEGORIES: set[str] = {
    "helpful_response",
    "accurate_information",
    "comprehensive_answer",
    "well_formatted",
}
NEGATIVE_CATEGORIES: set[str] = {
    "incorrect_information",
    "unhelpful_response",
    "incomplete_answer",
    "inappropriate_content",
    "poor_formatting",
}

_SAFE_FEEDBACK_METADATA_KEYS: set[str] = {
    "rating",
    "category",
    "workspace_type",
    "target_type",
}


class FeedbackTargetNotFoundError(Exception):
    """Raised when feedback target is missing, non-assistant, or not owned by user."""


class FeedbackSummary(BaseModel):
    """Compact feedback summary embedded in conversation history and returned by feedback APIs."""

    rating: FeedbackRating
    category: str | None = None
    details: str | None = None
    updated_at: datetime


class FeedbackUpsertRequest(BaseModel):
    """Request payload for creating or updating feedback on an assistant message."""

    rating: FeedbackRating
    category: str | None = None
    details: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _validate_category_and_normalize(self) -> FeedbackUpsertRequest:
        if self.category is not None:
            cleaned_cat = self.category.strip()
            self.category = cleaned_cat or None
        if self.details is not None:
            cleaned_details = self.details.strip()
            self.details = cleaned_details or None

        FeedbackService.validate_category_for_rating(self.rating, self.category)
        return self


@dataclass(frozen=True)
class _ResolvedFeedbackTarget:
    """Internal resolved target metadata after strict ownership & assistant-role verification."""

    session_id: UUID | None
    langfuse_session_id: UUID | None
    trace_id: str | None
    workspace_type: str


class FeedbackService:
    """Manages cross-workspace assistant feedback persistence and ZDR-safe Langfuse score sync."""

    def __init__(self, ai_tracing: AITracingService | None = None) -> None:
        self.ai_tracing = ai_tracing

    @staticmethod
    def build_score_id(user_id: UUID, target_id: UUID) -> str:
        """Build deterministic Langfuse score_id for idempotent upsert & delete."""
        return f"feedback:{user_id}:{target_id}"

    @staticmethod
    def validate_category_for_rating(rating: FeedbackRating, category: str | None) -> str | None:
        """Ensure optional category belongs to the enum matching the rating."""
        if category is None:
            return None
        allowed = POSITIVE_CATEGORIES if rating == "positive" else NEGATIVE_CATEGORIES
        if category not in allowed:
            raise ValueError(
                f"Invalid category '{category}' for rating '{rating}'. "
                f"Allowed categories: {sorted(allowed)}."
            )
        return category

    @staticmethod
    async def _resolve_target(
        db: AsyncSession,
        *,
        user_id: UUID,
        target_type: FeedbackTargetType,
        target_id: UUID,
    ) -> _ResolvedFeedbackTarget | None:
        """Resolve target metadata while enforcing strict ownership and assistant-role rules."""
        if target_type == "session_turn":
            stmt = (
                select(SessionTurnModel, ResearchSessionModel)
                .join(
                    ResearchSessionModel,
                    SessionTurnModel.session_id == ResearchSessionModel.id,
                )
                .where(
                    SessionTurnModel.id == target_id,
                    ResearchSessionModel.user_id == user_id,
                )
            )
            row = (await db.execute(stmt)).first()
            if row is None:
                return None
            turn, session = row
            return _ResolvedFeedbackTarget(
                session_id=turn.session_id,
                langfuse_session_id=turn.session_id,
                trace_id=turn.trace_id,
                workspace_type=session.workspace_type or "reading",
            )

        if target_type == "graph_message":
            stmt = (
                select(GraphMessageModel, ResearchSessionModel)
                .outerjoin(
                    ResearchSessionModel,
                    GraphMessageModel.thread_id == ResearchSessionModel.id,
                )
                .where(
                    GraphMessageModel.id == target_id,
                    GraphMessageModel.role == "assistant",
                )
            )
            row = (await db.execute(stmt)).first()
            if row is None:
                return None
            msg, session = row
            if msg.thread_id is not None:
                if session is None or session.user_id != user_id:
                    return None
            elif msg.user_id != user_id:
                return None
            return _ResolvedFeedbackTarget(
                session_id=msg.thread_id,
                langfuse_session_id=msg.thread_id,
                trace_id=msg.trace_id,
                workspace_type="graph",
            )

        if target_type == "draft_message":
            stmt = (
                select(DraftMessageModel, DraftModel)
                .join(DraftModel, DraftMessageModel.draft_id == DraftModel.id)
                .where(
                    DraftMessageModel.id == target_id,
                    DraftMessageModel.role == "assistant",
                    DraftModel.user_id == user_id,
                )
            )
            row = (await db.execute(stmt)).first()
            if row is None:
                return None
            msg, _draft = row
            return _ResolvedFeedbackTarget(
                session_id=msg.thread_id,
                langfuse_session_id=msg.thread_id or msg.draft_id,
                trace_id=msg.trace_id,
                workspace_type="writing",
            )

        return None

    async def upsert_feedback(
        self,
        db: AsyncSession,
        *,
        user_id: UUID,
        target_type: FeedbackTargetType,
        target_id: UUID,
        rating: FeedbackRating,
        category: str | None = None,
        details: str | None = None,
    ) -> FeedbackSummary:
        """Create or update feedback in PostgreSQL and dispatch a ZDR-safe Langfuse score."""
        normalized_category = category.strip() if isinstance(category, str) else None
        normalized_category = normalized_category or None
        normalized_details = details.strip() if isinstance(details, str) else None
        normalized_details = normalized_details or None

        self.validate_category_for_rating(rating, normalized_category)

        target = await self._resolve_target(
            db,
            user_id=user_id,
            target_type=target_type,
            target_id=target_id,
        )
        if target is None:
            raise FeedbackTargetNotFoundError(
                f"Assistant target '{target_type}:{target_id}' not found."
            )

        existing_stmt = select(AssistantMessageFeedbackModel).where(
            AssistantMessageFeedbackModel.user_id == user_id,
            AssistantMessageFeedbackModel.target_type == target_type,
            AssistantMessageFeedbackModel.target_id == target_id,
        )
        existing = (await db.execute(existing_stmt)).scalar_one_or_none()
        now = datetime.now(UTC)

        if existing is not None:
            existing.rating = rating
            existing.category = normalized_category
            existing.details = normalized_details
            existing.session_id = target.session_id
            existing.trace_id = target.trace_id
            existing.updated_at = now
            row = existing
            await db.flush()
        else:
            row = AssistantMessageFeedbackModel(
                user_id=user_id,
                target_type=target_type,
                target_id=target_id,
                session_id=target.session_id,
                rating=rating,
                category=normalized_category,
                details=normalized_details,
                trace_id=target.trace_id,
                created_at=now,
                updated_at=now,
            )
            try:
                async with db.begin_nested():
                    db.add(row)
                    await db.flush()
            except IntegrityError:
                existing = (await db.execute(existing_stmt)).scalar_one_or_none()
                if existing is None:
                    raise
                existing.rating = rating
                existing.category = normalized_category
                existing.details = normalized_details
                existing.session_id = target.session_id
                existing.trace_id = target.trace_id
                existing.updated_at = now
                row = existing
                await db.flush()

        await db.refresh(row)

        if self.ai_tracing is not None:
            score_id = self.build_score_id(user_id=user_id, target_id=target_id)
            try:
                self.ai_tracing.record_score(
                    name="user_feedback",
                    value=1.0 if rating == "positive" else 0.0,
                    trace_id=target.trace_id,
                    session_id=(
                        str(target.langfuse_session_id) if target.langfuse_session_id else None
                    ),
                    score_id=score_id,
                    comment=normalized_details,
                    metadata={
                        "rating": rating,
                        "category": normalized_category,
                        "workspace_type": target.workspace_type,
                        "target_type": target_type,
                    },
                    unmask_metadata_keys=set(_SAFE_FEEDBACK_METADATA_KEYS),
                    omit_comment_under_zdr=True,
                )
            except Exception as exc:
                logger.warning(
                    "feedback_langfuse_record_score_error",
                    score_id=score_id,
                    error=scrub_sensitive_text(str(exc)),
                )

        return FeedbackSummary(
            rating=row.rating,  # type: ignore[arg-type]
            category=row.category,
            details=row.details,
            updated_at=row.updated_at,
        )

    async def delete_feedback(
        self,
        db: AsyncSession,
        *,
        user_id: UUID,
        target_type: FeedbackTargetType,
        target_id: UUID,
    ) -> bool:
        """Delete feedback row idempotently after verifying ownership, and delete Langfuse score."""
        target = await self._resolve_target(
            db,
            user_id=user_id,
            target_type=target_type,
            target_id=target_id,
        )
        if target is None:
            raise FeedbackTargetNotFoundError(
                f"Assistant target '{target_type}:{target_id}' not found."
            )

        existing_stmt = select(AssistantMessageFeedbackModel).where(
            AssistantMessageFeedbackModel.user_id == user_id,
            AssistantMessageFeedbackModel.target_type == target_type,
            AssistantMessageFeedbackModel.target_id == target_id,
        )
        existing = (await db.execute(existing_stmt)).scalar_one_or_none()
        deleted = False
        if existing is not None:
            await db.delete(existing)
            await db.flush()
            deleted = True

        if self.ai_tracing is not None:
            score_id = self.build_score_id(user_id=user_id, target_id=target_id)
            try:
                self.ai_tracing.delete_score(score_id)
            except Exception as exc:
                logger.warning(
                    "feedback_langfuse_delete_score_error",
                    score_id=score_id,
                    error=scrub_sensitive_text(str(exc)),
                )

        return deleted

    @staticmethod
    async def get_feedback_map(
        db: AsyncSession,
        user_id: UUID,
        target_type: FeedbackTargetType,
        target_ids: Sequence[UUID],
    ) -> dict[UUID, FeedbackSummary]:
        """Batch-fetch user feedback for a sequence of target IDs in a single SQL IN query."""
        if not target_ids:
            return {}

        unique_ids = list(dict.fromkeys(target_ids))
        stmt = select(AssistantMessageFeedbackModel).where(
            AssistantMessageFeedbackModel.user_id == user_id,
            AssistantMessageFeedbackModel.target_type == target_type,
            AssistantMessageFeedbackModel.target_id.in_(unique_ids),
        )
        rows = (await db.execute(stmt)).scalars().all()
        return {
            row.target_id: FeedbackSummary(
                rating=row.rating,  # type: ignore[arg-type]
                category=row.category,
                details=row.details,
                updated_at=row.updated_at,
            )
            for row in rows
        }
