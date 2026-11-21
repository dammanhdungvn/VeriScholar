"""Database model for unified cross-workspace assistant message feedback."""

from typing import Any
from uuid import UUID

from api.db.models.base import IdentifiableTimestampedModel
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column


class AssistantMessageFeedbackModel(IdentifiableTimestampedModel):
    """Per-user polymorphic feedback across Reading, Graph, and Writing assistant messages."""

    __tablename__ = "assistant_message_feedbacks"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[UUID] = mapped_column(nullable=False)
    session_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("research_sessions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    rating: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "target_type",
            "target_id",
            name="uq_assistant_feedback_user_target",
        ),
        Index("ix_assistant_feedback_target", "target_type", "target_id"),
        CheckConstraint(
            "target_type IN ('session_turn', 'graph_message', 'draft_message')",
            name="ck_assistant_feedback_target_type",
        ),
        CheckConstraint(
            "rating IN ('positive', 'negative')",
            name="ck_assistant_feedback_rating",
        ),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
