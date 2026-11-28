"""Database models for Study Studio (scratchpads, lesson folders, lessons, and chat messages)."""

from typing import Any
from uuid import UUID

from api.db.models.base import IdentifiableTimestampedModel
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

JSONType = JSONB().with_variant(JSON(), "sqlite")

LESSON_FORMAT_TYPES: tuple[str, ...] = (
    "80_20_guide",
    "literature_matrix",
    "math_breakdown",
    "active_recall",
    "research_gaps",
    "custom",
)


class PaperScratchpadModel(IdentifiableTimestampedModel):
    """Per-document freeform markdown scratchpad in the Reading workspace."""

    __tablename__ = "paper_scratchpads"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "document_id",
            name="uq_paper_scratchpads_user_document",
        ),
    )


class LessonFolderModel(IdentifiableTimestampedModel):
    """User-organized folder for grouping saved Study Studio lessons."""

    __tablename__ = "lesson_folders"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    display_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_lesson_folders_user_name"),
        Index("idx_lesson_folders_user_order", "user_id", "display_order"),
    )


class StudyLessonModel(IdentifiableTimestampedModel):
    """Synthesized reusable study guide or lesson created in Study Studio."""

    __tablename__ = "study_lessons"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    folder_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("lesson_folders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    format_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="custom", server_default="custom"
    )
    markdown_content: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    source_note_ids: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    source_document_ids: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    source_attributions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )

    __table_args__ = (
        CheckConstraint(
            "format_type IN ("
            "'80_20_guide', 'literature_matrix', 'math_breakdown', "
            "'active_recall', 'research_gaps', 'custom'"
            ")",
            name="ck_study_lessons_format_type",
        ),
        Index("idx_study_lessons_user_folder", "user_id", "folder_id", "updated_at"),
    )


class StudyMessageModel(IdentifiableTimestampedModel):
    """Conversation turn for /notes Study Assistant threads."""

    __tablename__ = "study_messages"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    thread_id: Mapped[UUID] = mapped_column(
        ForeignKey("research_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    reasoning_trace: Mapped[str | None] = mapped_column(Text, nullable=True)
    selected_note_ids: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    synthesis_config: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    source_attributions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    follow_up_suggestions: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)

    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'assistant')",
            name="ck_study_messages_role",
        ),
        Index("idx_study_messages_thread_time", "thread_id", "created_at"),
    )
