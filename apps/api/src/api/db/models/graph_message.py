"""Database model for Graph Workspace Assistant Conversation Turns."""

from typing import Any
from uuid import UUID

from api.db.models.base import IdentifiableTimestampedModel
from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

JSONType = JSONB().with_variant(JSON(), "sqlite")


class GraphMessageModel(IdentifiableTimestampedModel):
    """Stores conversation turns, tool calls, spotlight items, and candidates for Graph Agent."""

    __tablename__ = "graph_messages"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    thread_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("research_sessions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    folder_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("folders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    reasoning_trace: Mapped[str | None] = mapped_column(Text, nullable=True)
    tool_calls: Mapped[dict | list | None] = mapped_column(JSONType, nullable=True)
    spotlight_data: Mapped[dict | list | None] = mapped_column(JSONType, nullable=True)
    arxiv_candidates: Mapped[dict | list | None] = mapped_column(JSONType, nullable=True)
    source_attributions: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONType, nullable=True
    )
    timeline_events: Mapped[dict | list | None] = mapped_column(JSONType, nullable=True)
    thought_duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    worked_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    quotes_metadata: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONType, nullable=True)
    attachments_metadata: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONType, nullable=True
    )
    follow_up_suggestions: Mapped[list[str] | None] = mapped_column(JSONType, nullable=True)

    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'assistant', 'tool')",
            name="ck_graph_messages_role",
        ),
        Index("idx_graph_messages_thread_time", "thread_id", "created_at"),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
