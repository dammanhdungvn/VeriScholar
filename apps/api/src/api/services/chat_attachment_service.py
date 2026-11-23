"""Private image attachment validation, storage, and multimodal turn serialization."""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from api.core.config import settings
from api.db.models.chat_attachment import ChatAttachmentModel
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_WORKSPACE_TYPES = frozenset({"reading", "graph", "writing"})


def get_chat_attachments_root(storage_root: Path | None = None) -> Path:
    """Return the private root directory for chat image attachments (outside CAS blobs)."""
    if storage_root is not None:
        return storage_root
    return Path(settings.STORAGE_DIR).parent / "chat_attachments"


def detect_image_type_from_magic_bytes(content_bytes: bytes) -> tuple[str, str] | None:
    """Detect (mime_type, extension) strictly from magic bytes for PNG, JPEG, and WEBP."""
    if content_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("image/png", "png")
    if content_bytes.startswith(b"\xff\xd8\xff"):
        return ("image/jpeg", "jpg")
    if (
        len(content_bytes) >= 12
        and content_bytes[0:4] == b"RIFF"
        and content_bytes[8:12] == b"WEBP"
    ):
        return ("image/webp", "webp")
    return None


def _sanitize_filename(filename: str | None, ext: str) -> str:
    """Strip directory components and bound length for safe storage & metadata display."""
    cleaned = Path(filename or "").name.strip()
    if not cleaned or cleaned in (".", ".."):
        cleaned = f"image.{ext}"
    return cleaned[:255]


def serialize_attachment_metadata(att: ChatAttachmentModel) -> dict[str, Any]:
    """Build JSON-safe attachment metadata dict persisted on chat turns/messages."""
    return {
        "id": str(att.id),
        "filename": att.filename,
        "mime_type": att.mime_type,
        "size_bytes": att.size_bytes,
        "url": f"/api/v1/attachments/{att.id}",
        "text_summary": att.text_summary,
    }


async def validate_and_store_image(
    db: AsyncSession,
    user_id: UUID,
    workspace_type: str,
    filename: str,
    content_bytes: bytes,
    declared_content_type: str | None = None,
    storage_root: Path | None = None,
) -> ChatAttachmentModel:
    """Validate image size & magic bytes, write to user-scoped private disk, and persist DB row."""
    _ = declared_content_type  # Intentionally ignored; magic bytes are authoritative.

    if workspace_type not in ALLOWED_WORKSPACE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_WORKSPACE_TYPE",
                "message": "workspace_type must be one of: reading, graph, writing.",
            },
        )

    if not content_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "EMPTY_FILE",
                "message": "Uploaded image file is empty.",
            },
        )

    if len(content_bytes) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "FILE_TOO_LARGE",
                "message": f"Image exceeds maximum allowed size of {MAX_ATTACHMENT_BYTES} bytes.",
            },
        )

    detected = detect_image_type_from_magic_bytes(content_bytes)
    if detected is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_IMAGE_TYPE",
                "message": "Only valid PNG, JPEG, and WEBP images are supported.",
            },
        )

    mime_type, ext = detected
    safe_filename = _sanitize_filename(filename, ext)
    attachment_id = uuid4()

    base_root = get_chat_attachments_root(storage_root)
    user_dir = base_root / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)

    target_path = user_dir / f"{attachment_id}.{ext}"
    resolved_user_dir = user_dir.resolve()
    resolved_target = target_path.resolve()
    if not resolved_target.is_relative_to(resolved_user_dir):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_STORAGE_PATH",
                "message": "Resolved attachment path escapes user storage directory.",
            },
        )

    await asyncio.to_thread(resolved_target.write_bytes, content_bytes)

    attachment = ChatAttachmentModel(
        id=attachment_id,
        user_id=user_id,
        workspace_type=workspace_type,
        filename=safe_filename,
        mime_type=mime_type,
        size_bytes=len(content_bytes),
        storage_path=str(resolved_target),
        text_summary=None,
    )
    db.add(attachment)
    await db.flush()
    return attachment


async def get_owned_attachment_bytes(
    db: AsyncSession,
    user_id: UUID,
    attachment_id: UUID | str,
    storage_root: Path | None = None,
) -> tuple[ChatAttachmentModel, bytes]:
    """Load attachment record and bytes only when owned by user_id and inside private root."""
    try:
        att_uuid = attachment_id if isinstance(attachment_id, UUID) else UUID(str(attachment_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ATTACHMENT_NOT_FOUND", "message": "Attachment not found."},
        ) from exc

    stmt = select(ChatAttachmentModel).where(
        ChatAttachmentModel.id == att_uuid,
        ChatAttachmentModel.user_id == user_id,
    )
    attachment = (await db.execute(stmt)).scalar_one_or_none()
    if attachment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ATTACHMENT_NOT_FOUND", "message": "Attachment not found."},
        )

    base_root = get_chat_attachments_root(storage_root).resolve()
    resolved_path = Path(attachment.storage_path).resolve()
    if not resolved_path.is_relative_to(base_root) or not resolved_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ATTACHMENT_NOT_FOUND", "message": "Attachment file not found."},
        )

    raw_bytes = await asyncio.to_thread(resolved_path.read_bytes)
    return attachment, raw_bytes


async def build_current_turn_image_inputs(
    db: AsyncSession,
    user_id: UUID,
    attachment_ids: Sequence[UUID | str],
    storage_root: Path | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build Responses API input_image blocks and JSON metadata for the current turn."""
    if not attachment_ids:
        return ([], [])

    seen: set[str] = set()
    image_blocks: list[dict[str, Any]] = []
    metadata_list: list[dict[str, Any]] = []

    for raw_id in attachment_ids:
        key = str(raw_id)
        if key in seen:
            continue
        seen.add(key)

        att, raw_bytes = await get_owned_attachment_bytes(
            db, user_id, raw_id, storage_root=storage_root
        )
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        image_blocks.append(
            {
                "type": "input_image",
                "image_url": f"data:{att.mime_type};base64,{b64}",
            }
        )
        metadata_list.append(serialize_attachment_metadata(att))

    return image_blocks, metadata_list


def format_history_attachments_summary(
    attachments_metadata: Sequence[dict[str, Any]] | None,
) -> str:
    """Format prior-turn attachments into concise text without embedding base64 payloads."""
    if not attachments_metadata:
        return ""

    entries: list[str] = []
    for item in attachments_metadata:
        if not isinstance(item, dict):
            continue
        filename = str(item.get("filename") or "image").strip()
        summary = str(item.get("text_summary") or "").strip()
        if summary:
            entries.append(f"{filename}: {summary}")
        else:
            mime_type = str(item.get("mime_type") or "image").strip()
            entries.append(f"{filename} ({mime_type})")

    if not entries:
        return ""
    return f"[Attached Image Summary: {'; '.join(entries)}]"


class ChatAttachmentService:
    """Service wrapper for private chat image attachment operations."""

    def __init__(self, storage_root: Path | None = None) -> None:
        self._storage_root = storage_root

    async def validate_and_store_image(
        self,
        db: AsyncSession,
        user_id: UUID,
        workspace_type: str,
        filename: str,
        content_bytes: bytes,
        declared_content_type: str | None = None,
    ) -> ChatAttachmentModel:
        return await validate_and_store_image(
            db=db,
            user_id=user_id,
            workspace_type=workspace_type,
            filename=filename,
            content_bytes=content_bytes,
            declared_content_type=declared_content_type,
            storage_root=self._storage_root,
        )

    async def get_owned_attachment_bytes(
        self,
        db: AsyncSession,
        user_id: UUID,
        attachment_id: UUID | str,
    ) -> tuple[ChatAttachmentModel, bytes]:
        return await get_owned_attachment_bytes(
            db=db,
            user_id=user_id,
            attachment_id=attachment_id,
            storage_root=self._storage_root,
        )

    async def build_current_turn_image_inputs(
        self,
        db: AsyncSession,
        user_id: UUID,
        attachment_ids: Sequence[UUID | str],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        return await build_current_turn_image_inputs(
            db=db,
            user_id=user_id,
            attachment_ids=attachment_ids,
            storage_root=self._storage_root,
        )

    @staticmethod
    def format_history_attachments_summary(
        attachments_metadata: Sequence[dict[str, Any]] | None,
    ) -> str:
        return format_history_attachments_summary(attachments_metadata)
