"""REST API endpoints for Study Studio (scratchpads, lesson folders, and study lessons)."""

from __future__ import annotations

from uuid import UUID

from api.db.models.user import UserModel
from api.db.session import get_db
from api.deps import get_current_user, get_embedding_service
from api.schemas.envelope import SingleResponseEnvelope
from api.schemas.error import ErrorResponse
from api.schemas.study import (
    LessonFolderCreateRequest,
    LessonFolderResponse,
    LessonFolderUpdateRequest,
    LessonFormatType,
    PaperScratchpadResponse,
    PaperScratchpadUpdateRequest,
    StudyChatStreamRequest,
    StudyLessonCreateRequest,
    StudyLessonResponse,
    StudyLessonUpdateRequest,
    StudyMessageResponse,
    StudyThreadCreateRequest,
    StudyThreadResponse,
    StudyThreadUpdateRequest,
)
from api.services.embedding_service import EmbeddingService
from api.services.study_assistant_service import StudyAssistantService
from api.services.study_lesson_service import StudyLessonService
from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/study", tags=["study"])


def get_study_lesson_service(
    db: AsyncSession = Depends(get_db),
) -> StudyLessonService:
    """Dependency providing StudyLessonService bound to request database session."""
    return StudyLessonService(db=db)


def get_study_assistant_service(
    db: AsyncSession = Depends(get_db),
    embedding_service: EmbeddingService | None = Depends(get_embedding_service),
) -> StudyAssistantService:
    """Dependency providing StudyAssistantService bound to request database session."""
    return StudyAssistantService(db=db, embedding_service=embedding_service)


# ==============================================================================
# Paper Scratchpads
# ==============================================================================


@router.get(
    "/scratchpads/{document_id}",
    response_model=SingleResponseEnvelope[PaperScratchpadResponse],
    summary="Get paper scratchpad",
    responses={
        200: {"description": "Scratchpad retrieved successfully."},
        404: {"model": ErrorResponse, "description": "Document not found."},
    },
)
async def get_paper_scratchpad(
    document_id: UUID,
    current_user: UserModel = Depends(get_current_user),
    service: StudyLessonService = Depends(get_study_lesson_service),
) -> SingleResponseEnvelope[PaperScratchpadResponse]:
    """Fetch the freeform scratchpad for a user-owned document."""
    data = await service.get_scratchpad(user_id=current_user.id, document_id=document_id)
    return SingleResponseEnvelope(data=data)


@router.put(
    "/scratchpads/{document_id}",
    response_model=SingleResponseEnvelope[PaperScratchpadResponse],
    summary="Upsert paper scratchpad",
    responses={
        200: {"description": "Scratchpad saved successfully."},
        404: {"model": ErrorResponse, "description": "Document not found."},
    },
)
async def upsert_paper_scratchpad(
    document_id: UUID,
    payload: PaperScratchpadUpdateRequest,
    current_user: UserModel = Depends(get_current_user),
    service: StudyLessonService = Depends(get_study_lesson_service),
) -> SingleResponseEnvelope[PaperScratchpadResponse]:
    """Create or update the freeform scratchpad for a user-owned document."""
    data = await service.upsert_scratchpad(
        user_id=current_user.id,
        document_id=document_id,
        payload=payload,
    )
    return SingleResponseEnvelope(data=data)


# ==============================================================================
# Lesson Folders
# ==============================================================================


@router.get(
    "/folders",
    response_model=SingleResponseEnvelope[list[LessonFolderResponse]],
    summary="List lesson folders",
)
async def list_lesson_folders(
    current_user: UserModel = Depends(get_current_user),
    service: StudyLessonService = Depends(get_study_lesson_service),
) -> SingleResponseEnvelope[list[LessonFolderResponse]]:
    """List all Study Studio lesson folders belonging to the authenticated user."""
    data = await service.list_folders(user_id=current_user.id)
    return SingleResponseEnvelope(data=data)


@router.post(
    "/folders",
    status_code=status.HTTP_201_CREATED,
    response_model=SingleResponseEnvelope[LessonFolderResponse],
    summary="Create lesson folder",
    responses={
        201: {"description": "Lesson folder created."},
        409: {"model": ErrorResponse, "description": "Folder name already exists."},
    },
)
async def create_lesson_folder(
    payload: LessonFolderCreateRequest,
    current_user: UserModel = Depends(get_current_user),
    service: StudyLessonService = Depends(get_study_lesson_service),
) -> SingleResponseEnvelope[LessonFolderResponse]:
    """Create a new lesson folder."""
    data = await service.create_folder(user_id=current_user.id, payload=payload)
    return SingleResponseEnvelope(data=data)


@router.patch(
    "/folders/{folder_id}",
    response_model=SingleResponseEnvelope[LessonFolderResponse],
    summary="Update lesson folder",
    responses={
        200: {"description": "Lesson folder updated."},
        404: {"model": ErrorResponse, "description": "Lesson folder not found."},
        409: {"model": ErrorResponse, "description": "Folder name already exists."},
    },
)
async def update_lesson_folder(
    folder_id: UUID,
    payload: LessonFolderUpdateRequest,
    current_user: UserModel = Depends(get_current_user),
    service: StudyLessonService = Depends(get_study_lesson_service),
) -> SingleResponseEnvelope[LessonFolderResponse]:
    """Rename or reorder an existing lesson folder."""
    data = await service.update_folder(
        user_id=current_user.id,
        folder_id=folder_id,
        payload=payload,
    )
    return SingleResponseEnvelope(data=data)


@router.delete(
    "/folders/{folder_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete lesson folder (preserves lessons as Uncategorized)",
    responses={
        204: {"description": "Lesson folder deleted; lessons moved to Uncategorized."},
        404: {"model": ErrorResponse, "description": "Lesson folder not found."},
    },
)
async def delete_lesson_folder(
    folder_id: UUID,
    current_user: UserModel = Depends(get_current_user),
    service: StudyLessonService = Depends(get_study_lesson_service),
) -> Response:
    """Delete a lesson folder without deleting its contained lessons."""
    await service.delete_folder(user_id=current_user.id, folder_id=folder_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ==============================================================================
# Study Lessons
# ==============================================================================


@router.get(
    "/lessons",
    response_model=SingleResponseEnvelope[list[StudyLessonResponse]],
    summary="List study lessons",
)
async def list_study_lessons(
    folder_id: UUID | None = Query(default=None, description="Filter by lesson folder ID."),
    format_type: LessonFormatType | None = Query(
        default=None, description="Filter by lesson format type."
    ),
    q: str | None = Query(default=None, description="Search title and markdown content."),
    current_user: UserModel = Depends(get_current_user),
    service: StudyLessonService = Depends(get_study_lesson_service),
) -> SingleResponseEnvelope[list[StudyLessonResponse]]:
    """List Study Studio lessons with optional filtering."""
    data = await service.list_lessons(
        user_id=current_user.id,
        folder_id=folder_id,
        format_type=format_type,
        q=q,
    )
    return SingleResponseEnvelope(data=data)


@router.post(
    "/lessons",
    status_code=status.HTTP_201_CREATED,
    response_model=SingleResponseEnvelope[StudyLessonResponse],
    summary="Create study lesson",
    responses={
        201: {"description": "Study lesson created."},
        404: {"model": ErrorResponse, "description": "Target lesson folder not found."},
    },
)
async def create_study_lesson(
    payload: StudyLessonCreateRequest,
    current_user: UserModel = Depends(get_current_user),
    service: StudyLessonService = Depends(get_study_lesson_service),
) -> SingleResponseEnvelope[StudyLessonResponse]:
    """Create a new saved Study Studio lesson."""
    data = await service.create_lesson(user_id=current_user.id, payload=payload)
    return SingleResponseEnvelope(data=data)


@router.get(
    "/lessons/{lesson_id}",
    response_model=SingleResponseEnvelope[StudyLessonResponse],
    summary="Get study lesson",
    responses={
        200: {"description": "Study lesson retrieved."},
        404: {"model": ErrorResponse, "description": "Study lesson not found."},
    },
)
async def get_study_lesson(
    lesson_id: UUID,
    current_user: UserModel = Depends(get_current_user),
    service: StudyLessonService = Depends(get_study_lesson_service),
) -> SingleResponseEnvelope[StudyLessonResponse]:
    """Get a single study lesson by ID."""
    data = await service.get_lesson(user_id=current_user.id, lesson_id=lesson_id)
    return SingleResponseEnvelope(data=data)


@router.patch(
    "/lessons/{lesson_id}",
    response_model=SingleResponseEnvelope[StudyLessonResponse],
    summary="Update study lesson",
    responses={
        200: {"description": "Study lesson updated."},
        404: {"model": ErrorResponse, "description": "Lesson or folder not found."},
    },
)
async def update_study_lesson(
    lesson_id: UUID,
    payload: StudyLessonUpdateRequest,
    current_user: UserModel = Depends(get_current_user),
    service: StudyLessonService = Depends(get_study_lesson_service),
) -> SingleResponseEnvelope[StudyLessonResponse]:
    """Partially update a study lesson's title, folder, format, content, or sources."""
    data = await service.update_lesson(
        user_id=current_user.id,
        lesson_id=lesson_id,
        payload=payload,
    )
    return SingleResponseEnvelope(data=data)


@router.delete(
    "/lessons/{lesson_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete study lesson",
    responses={
        204: {"description": "Study lesson deleted."},
        404: {"model": ErrorResponse, "description": "Study lesson not found."},
    },
)
async def delete_study_lesson(
    lesson_id: UUID,
    current_user: UserModel = Depends(get_current_user),
    service: StudyLessonService = Depends(get_study_lesson_service),
) -> Response:
    """Delete a study lesson permanently."""
    await service.delete_lesson(user_id=current_user.id, lesson_id=lesson_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ==============================================================================
# Study Assistant Threads & Dual-Layer RAG Streaming
# ==============================================================================


@router.get(
    "/threads",
    response_model=SingleResponseEnvelope[list[StudyThreadResponse]],
    summary="List study assistant threads",
)
async def list_study_threads(
    current_user: UserModel = Depends(get_current_user),
    service: StudyAssistantService = Depends(get_study_assistant_service),
) -> SingleResponseEnvelope[list[StudyThreadResponse]]:
    """List all Study Studio assistant chat threads owned by the authenticated user."""
    data = await service.list_threads(user_id=current_user.id)
    return SingleResponseEnvelope(data=data)


@router.post(
    "/threads",
    status_code=status.HTTP_201_CREATED,
    response_model=SingleResponseEnvelope[StudyThreadResponse],
    summary="Create study assistant thread",
    responses={
        201: {"description": "Study thread created."},
    },
)
async def create_study_thread(
    payload: StudyThreadCreateRequest | None = None,
    current_user: UserModel = Depends(get_current_user),
    service: StudyAssistantService = Depends(get_study_assistant_service),
) -> SingleResponseEnvelope[StudyThreadResponse]:
    """Create a new Study Studio chat thread (workspace_type='notes')."""
    data = await service.create_thread(
        user_id=current_user.id,
        title=payload.title if payload is not None else None,
    )
    return SingleResponseEnvelope(data=data)


@router.get(
    "/threads/{thread_id}/messages",
    response_model=SingleResponseEnvelope[list[StudyMessageResponse]],
    summary="List study thread messages",
    responses={
        200: {"description": "Study thread messages retrieved."},
        404: {"model": ErrorResponse, "description": "Study thread not found."},
    },
)
async def list_study_thread_messages(
    thread_id: UUID,
    current_user: UserModel = Depends(get_current_user),
    service: StudyAssistantService = Depends(get_study_assistant_service),
) -> SingleResponseEnvelope[list[StudyMessageResponse]]:
    """Fetch chronological messages for a user-owned Study Studio thread."""
    data = await service.list_messages(user_id=current_user.id, thread_id=thread_id)
    return SingleResponseEnvelope(data=data)


@router.patch(
    "/threads/{thread_id}",
    response_model=SingleResponseEnvelope[StudyThreadResponse],
    summary="Rename study assistant thread",
    responses={
        200: {"description": "Study thread updated."},
        404: {"model": ErrorResponse, "description": "Study thread not found."},
    },
)
async def update_study_thread(
    thread_id: UUID,
    payload: StudyThreadUpdateRequest,
    current_user: UserModel = Depends(get_current_user),
    service: StudyAssistantService = Depends(get_study_assistant_service),
) -> SingleResponseEnvelope[StudyThreadResponse]:
    """Rename a user-owned Study Studio chat thread."""
    data = await service.update_thread(
        user_id=current_user.id,
        thread_id=thread_id,
        title=payload.title,
    )
    return SingleResponseEnvelope(data=data)


@router.delete(
    "/threads/{thread_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete study assistant thread",
    responses={
        204: {"description": "Study thread deleted."},
        404: {"model": ErrorResponse, "description": "Study thread not found."},
    },
)
async def delete_study_thread(
    thread_id: UUID,
    current_user: UserModel = Depends(get_current_user),
    service: StudyAssistantService = Depends(get_study_assistant_service),
) -> Response:
    """Delete a Study Studio chat thread and its conversation messages."""
    await service.delete_thread(user_id=current_user.id, thread_id=thread_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/threads/{thread_id}/messages:stream",
    summary="Stream Study Assistant Dual-Layer RAG response",
    responses={
        200: {
            "description": "Server-Sent Events stream (thinking|token|citations|title|done|error).",
            "content": {"text/event-stream": {}},
        },
        404: {"model": ErrorResponse, "description": "Study thread not found."},
    },
)
async def stream_study_thread_message(
    thread_id: UUID,
    payload: StudyChatStreamRequest,
    current_user: UserModel = Depends(get_current_user),
    service: StudyAssistantService = Depends(get_study_assistant_service),
) -> StreamingResponse:
    """Stream Dual-Layer RAG Study Assistant response over SSE."""
    await service.get_owned_thread(user_id=current_user.id, thread_id=thread_id)
    return StreamingResponse(
        service.stream_message(
            user_id=current_user.id,
            thread_id=thread_id,
            payload=payload,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
