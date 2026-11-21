"""Unified Cross-Workspace Assistant Message Feedback Endpoints."""

from __future__ import annotations

from uuid import UUID

from api.db.models.user import UserModel
from api.db.session import get_db
from api.deps import get_ai_tracing_service, get_current_user
from api.schemas.envelope import ResponseMeta, SingleResponseEnvelope
from api.schemas.error import ErrorResponse
from api.services.ai_tracing_service import AITracingService
from api.services.feedback_service import (
    FeedbackService,
    FeedbackSummary,
    FeedbackTargetNotFoundError,
    FeedbackTargetType,
    FeedbackUpsertRequest,
)
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.put(
    "/{target_type}/{target_id}",
    response_model=SingleResponseEnvelope[FeedbackSummary],
    summary="Submit or update feedback on an assistant message",
    responses={
        200: {"description": "Feedback saved and synced to telemetry."},
        401: {"model": ErrorResponse, "description": "Authentication required."},
        404: {"model": ErrorResponse, "description": "Assistant message target not found."},
        422: {"description": "Invalid target_type, rating, or rating/category pair."},
    },
)
async def upsert_feedback(
    target_type: FeedbackTargetType,
    target_id: UUID,
    payload: FeedbackUpsertRequest,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    ai_tracing: AITracingService = Depends(get_ai_tracing_service),
) -> SingleResponseEnvelope[FeedbackSummary]:
    """Create or update thumbs-up / thumbs-down feedback on an assistant response."""
    service = FeedbackService(ai_tracing=ai_tracing)
    try:
        summary = await service.upsert_feedback(
            db,
            user_id=current_user.id,
            target_type=target_type,
            target_id=target_id,
            rating=payload.rating,
            category=payload.category,
            details=payload.details,
        )
    except FeedbackTargetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "FEEDBACK_TARGET_NOT_FOUND",
                "message": str(exc),
                "action": "Verify target_type and target_id belong to your assistant messages.",
            },
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_FEEDBACK_PAYLOAD",
                "message": str(exc),
            },
        ) from exc

    return SingleResponseEnvelope(data=summary, meta=ResponseMeta())


@router.delete(
    "/{target_type}/{target_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove feedback from an assistant message (idempotent)",
    responses={
        204: {"description": "Feedback removed (idempotent)."},
        401: {"model": ErrorResponse, "description": "Authentication required."},
        404: {"model": ErrorResponse, "description": "Assistant message target not found."},
    },
)
async def delete_feedback(
    target_type: FeedbackTargetType,
    target_id: UUID,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    ai_tracing: AITracingService = Depends(get_ai_tracing_service),
) -> Response:
    """Idempotently remove previously submitted feedback on an assistant message."""
    service = FeedbackService(ai_tracing=ai_tracing)
    try:
        await service.delete_feedback(
            db,
            user_id=current_user.id,
            target_type=target_type,
            target_id=target_id,
        )
    except FeedbackTargetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "FEEDBACK_TARGET_NOT_FOUND",
                "message": str(exc),
                "action": "Verify target_type and target_id belong to your assistant messages.",
            },
        ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)
