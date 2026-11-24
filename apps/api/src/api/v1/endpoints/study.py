"""REST API endpoints for Study Studio (scratchpads, lesson folders, and study lessons)."""

from __future__ import annotations

from uuid import UUID

from api.db.models.user import UserModel
from api.db.session import get_db
from api.deps import get_current_user
from api.schemas.envelope import SingleResponseEnvelope
from api.schemas.error import ErrorResponse
from api.schemas.study import (
    LessonFolderCreateRequest,
    LessonFolderResponse,
    LessonFolderUpdateRequest,
    LessonFormatType,
    PaperScratchpadResponse,
    PaperScratchpadUpdateRequest,
    StudyLessonCreateRequest,
    StudyLessonResponse,
    StudyLessonUpdateRequest,
)
from api.services.study_lesson_service import StudyLessonService
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/study", tags=["study"])


def get_study_lesson_service(
    db: AsyncSession = Depends(get_db),
) -> StudyLessonService:
    """Dependency providing StudyLessonService bound to request database session."""
    return StudyLessonService(db=db)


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
