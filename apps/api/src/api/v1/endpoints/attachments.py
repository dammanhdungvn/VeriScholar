"""Private multimodal chat image attachment upload and retrieval endpoints."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from api.db.models.user import UserModel
from api.db.session import get_db
from api.deps import get_current_user
from api.schemas.envelope import ResponseMeta, SingleResponseEnvelope
from api.schemas.error import ErrorResponse
from api.services.chat_attachment_service import (
    MAX_ATTACHMENT_BYTES,
    get_owned_attachment_bytes,
    validate_and_store_image,
)
from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["attachments"])


class ChatAttachmentUploadData(BaseModel):
    """Metadata payload returned after uploading a private chat image attachment."""

    id: UUID
    filename: str
    mime_type: str
    size_bytes: int
    url: str
    text_summary: str | None = None


@router.post(
    "/attachments:upload",
    status_code=status.HTTP_201_CREATED,
    response_model=SingleResponseEnvelope[ChatAttachmentUploadData],
    summary="Upload a private image attachment for multimodal chat",
    responses={
        201: {"description": "Image validated and stored privately."},
        400: {"model": ErrorResponse, "description": "Invalid or empty image payload."},
        401: {"model": ErrorResponse, "description": "Authentication required."},
        413: {"model": ErrorResponse, "description": "Image exceeds 10 MB limit."},
    },
)
async def upload_chat_attachment(
    file: UploadFile = File(...),
    workspace_type: Literal["reading", "graph", "writing"] = Form("reading"),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SingleResponseEnvelope[ChatAttachmentUploadData]:
    """Validate PNG/JPEG/WEBP magic bytes, store privately under user scope, and return URL."""
    content_bytes = await file.read(MAX_ATTACHMENT_BYTES + 1)
    attachment = await validate_and_store_image(
        db=db,
        user_id=current_user.id,
        workspace_type=workspace_type,
        filename=file.filename or "",
        content_bytes=content_bytes,
        declared_content_type=file.content_type,
    )
    await db.commit()

    return SingleResponseEnvelope(
        data=ChatAttachmentUploadData(
            id=attachment.id,
            filename=attachment.filename,
            mime_type=attachment.mime_type,
            size_bytes=attachment.size_bytes,
            url=f"/api/v1/attachments/{attachment.id}",
            text_summary=attachment.text_summary,
        ),
        meta=ResponseMeta(),
    )


@router.get(
    "/attachments/{attachment_id}",
    summary="Fetch raw bytes for a privately owned chat image attachment",
    responses={
        200: {"description": "Raw image bytes."},
        401: {"model": ErrorResponse, "description": "Authentication required."},
        404: {"model": ErrorResponse, "description": "Attachment not found."},
    },
)
async def get_chat_attachment(
    attachment_id: UUID,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Serve private attachment bytes strictly to the owning authenticated user."""
    attachment, raw_bytes = await get_owned_attachment_bytes(
        db=db,
        user_id=current_user.id,
        attachment_id=attachment_id,
    )
    return Response(
        content=raw_bytes,
        media_type=attachment.mime_type,
        headers={"Cache-Control": "private, max-age=3600"},
    )
