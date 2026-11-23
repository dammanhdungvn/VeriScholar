"""Database model for private chat image attachments across Reading, Graph, and Writing."""

from typing import Any
from uuid import UUID

from api.db.models.base import IdentifiableTimestampedModel
from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column


class ChatAttachmentModel(IdentifiableTimestampedModel):
    """Stores user-owned private image attachments used in multimodal chat turns."""

    __tablename__ = "chat_attachments"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workspace_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="reading",
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    text_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint(
            "workspace_type IN ('reading', 'graph', 'writing')",
            name="ck_chat_attachments_workspace_type",
        ),
    )

    def __init__(self, **kwargs: Any) -> None:
        if "workspace_type" not in kwargs:
            kwargs["workspace_type"] = "reading"
        super().__init__(**kwargs)
