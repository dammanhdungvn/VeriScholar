"""Research Session database models."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from api.db.models.base import Base, IdentifiableTimestampedModel
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

JSONType = JSONB().with_variant(JSON(), "sqlite")

if TYPE_CHECKING:
    from api.db.models.draft_message import DraftMessageModel
    from api.db.models.graph_message import GraphMessageModel
    from api.db.models.study import StudyMessageModel


class ResearchSessionModel(IdentifiableTimestampedModel):
    """Represents a research inquiry and multi-paper reading session (1 - 5 papers)."""

    __tablename__ = "research_sessions"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user = relationship("UserModel", foreign_keys=[user_id])
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    active_document_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    viewport_state: Mapped[dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"),
        nullable=False,
        default=lambda: {"page": 1, "zoom_ratio": 1.0, "scroll_top": 0.0},
    )
    active_tab: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="chat",
    )
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    workspace_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="reading",
        server_default="reading",
    )
    draft_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("drafts.id", ondelete="CASCADE", use_alter=True), nullable=True, index=True
    )
    folder_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("folders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    memory_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    memory_summary_turn_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    draft_messages: Mapped[list["DraftMessageModel"]] = relationship(
        "DraftMessageModel",
        foreign_keys="DraftMessageModel.thread_id",
        cascade="all, delete-orphan",
    )
    graph_messages: Mapped[list["GraphMessageModel"]] = relationship(
        "GraphMessageModel",
        foreign_keys="GraphMessageModel.thread_id",
        cascade="all, delete-orphan",
    )
    study_messages: Mapped[list["StudyMessageModel"]] = relationship(
        "StudyMessageModel",
        foreign_keys="StudyMessageModel.thread_id",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            "workspace_type IN ('reading', 'writing', 'graph', 'notes')",
            name="ck_research_sessions_workspace_type",
        ),
        Index("idx_sessions_user_archived", "user_id", "is_archived", "updated_at"),
        Index(
            "idx_sessions_user_workspace_archived",
            "user_id",
            "workspace_type",
            "is_archived",
            "updated_at",
        ),
    )

    def __init__(self, **kwargs: Any) -> None:
        if "workspace_type" not in kwargs:
            kwargs["workspace_type"] = "reading"
        if "memory_summary_turn_count" not in kwargs:
            kwargs["memory_summary_turn_count"] = 0
        super().__init__(**kwargs)


class SessionDocumentModel(Base):
    """Many-to-many junction linking documents to research sessions (max 5)."""

    __tablename__ = "session_documents"

    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )


class SessionThreadModel(IdentifiableTimestampedModel):
    """Conversation sub-thread within a Reading Project session."""

    __tablename__ = "session_threads"

    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="New Chat",
    )
    memory_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    memory_summary_turn_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    __table_args__ = (
        Index("idx_session_threads_session_updated", "session_id", "updated_at"),
        Index("idx_session_threads_user_session", "user_id", "session_id"),
    )


class SessionTurnModel(Base):
    """1NF atomic research session Q&A turn."""

    __tablename__ = "session_turns"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    thread_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("session_threads.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"),
        nullable=False,
        default=list,
    )
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    finish_reason: Mapped[str] = mapped_column(
        String(30),
        default="stop",
        nullable=False,
    )
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    quotes_metadata: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONType, nullable=True)
    attachments_metadata: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONType, nullable=True
    )
    follow_up_suggestions: Mapped[list[str] | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    __table_args__ = (
        Index("idx_session_turns_user_session", "user_id", "session_id"),
        Index("idx_session_turns_session_created", "session_id", "created_at"),
        Index("idx_session_turns_thread_created", "thread_id", "created_at"),
    )
