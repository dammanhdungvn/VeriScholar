"""Service layer for Study Studio scratchpads, lesson folders, and study lessons."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from api.db.models.document import DocumentModel
from api.db.models.study import (
    LessonFolderModel,
    PaperScratchpadModel,
    StudyLessonModel,
)
from api.schemas.study import (
    LessonFolderCreateRequest,
    LessonFolderResponse,
    LessonFolderUpdateRequest,
    PaperScratchpadResponse,
    PaperScratchpadUpdateRequest,
    StudyLessonCreateRequest,
    StudyLessonResponse,
    StudyLessonUpdateRequest,
)
from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession


class StudyLessonService:
    """Handles persistence and multi-tenant isolation for Study Studio resources."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _require_owned_document(self, user_id: UUID, document_id: UUID) -> DocumentModel:
        stmt = select(DocumentModel).where(
            DocumentModel.id == document_id,
            DocumentModel.user_id == user_id,
        )
        document = (await self.db.execute(stmt)).scalar_one_or_none()
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "DOCUMENT_NOT_FOUND",
                    "message": "Document not found.",
                },
            )
        return document

    async def _require_owned_folder(self, user_id: UUID, folder_id: UUID) -> LessonFolderModel:
        stmt = select(LessonFolderModel).where(
            LessonFolderModel.id == folder_id,
            LessonFolderModel.user_id == user_id,
        )
        folder = (await self.db.execute(stmt)).scalar_one_or_none()
        if folder is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "LESSON_FOLDER_NOT_FOUND",
                    "message": "Lesson folder not found.",
                },
            )
        return folder

    async def _require_owned_lesson(self, user_id: UUID, lesson_id: UUID) -> StudyLessonModel:
        stmt = select(StudyLessonModel).where(
            StudyLessonModel.id == lesson_id,
            StudyLessonModel.user_id == user_id,
        )
        lesson = (await self.db.execute(stmt)).scalar_one_or_none()
        if lesson is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "STUDY_LESSON_NOT_FOUND",
                    "message": "Study lesson not found.",
                },
            )
        return lesson

    async def _count_lessons_in_folder(self, user_id: UUID, folder_id: UUID) -> int:
        stmt = select(func.count(StudyLessonModel.id)).where(
            StudyLessonModel.user_id == user_id,
            StudyLessonModel.folder_id == folder_id,
        )
        return int((await self.db.execute(stmt)).scalar_one() or 0)

    def _to_lesson_response(
        self,
        lesson: StudyLessonModel,
        folder_name: str | None = None,
    ) -> StudyLessonResponse:
        return StudyLessonResponse(
            id=lesson.id,
            user_id=lesson.user_id,
            folder_id=lesson.folder_id,
            folder_name=folder_name,
            title=lesson.title,
            format_type=lesson.format_type,  # type: ignore[arg-type]
            markdown_content=lesson.markdown_content,
            source_note_ids=list(lesson.source_note_ids or []),
            source_document_ids=list(lesson.source_document_ids or []),
            source_attributions=list(lesson.source_attributions or []),
            created_at=lesson.created_at,
            updated_at=lesson.updated_at,
        )

    # ------------------------------------------------------------------
    # Paper Scratchpads
    # ------------------------------------------------------------------

    async def get_scratchpad(self, user_id: UUID, document_id: UUID) -> PaperScratchpadResponse:
        """Return persisted scratchpad or an empty response if not yet created."""
        await self._require_owned_document(user_id=user_id, document_id=document_id)
        stmt = select(PaperScratchpadModel).where(
            PaperScratchpadModel.user_id == user_id,
            PaperScratchpadModel.document_id == document_id,
        )
        row = (await self.db.execute(stmt)).scalar_one_or_none()
        if row is None:
            return PaperScratchpadResponse(
                id=None,
                user_id=user_id,
                document_id=document_id,
                content="",
                created_at=None,
                updated_at=None,
            )
        return PaperScratchpadResponse.model_validate(row)

    async def upsert_scratchpad(
        self,
        user_id: UUID,
        document_id: UUID,
        payload: PaperScratchpadUpdateRequest,
    ) -> PaperScratchpadResponse:
        """Create or update a paper's scratchpad idempotently."""
        await self._require_owned_document(user_id=user_id, document_id=document_id)
        stmt = select(PaperScratchpadModel).where(
            PaperScratchpadModel.user_id == user_id,
            PaperScratchpadModel.document_id == document_id,
        )
        row = (await self.db.execute(stmt)).scalar_one_or_none()
        now = datetime.now(UTC)
        if row is None:
            row = PaperScratchpadModel(
                user_id=user_id,
                document_id=document_id,
                content=payload.content,
            )
            self.db.add(row)
        else:
            row.content = payload.content
            row.updated_at = now
        await self.db.commit()
        await self.db.refresh(row)
        return PaperScratchpadResponse.model_validate(row)

    # ------------------------------------------------------------------
    # Lesson Folders
    # ------------------------------------------------------------------

    async def list_folders(self, user_id: UUID) -> list[LessonFolderResponse]:
        """List all lesson folders belonging to the user ordered by display_order."""
        stmt = (
            select(LessonFolderModel)
            .where(LessonFolderModel.user_id == user_id)
            .order_by(LessonFolderModel.display_order.asc(), LessonFolderModel.created_at.asc())
        )
        folders = (await self.db.execute(stmt)).scalars().all()
        if not folders:
            return []

        counts_stmt = (
            select(StudyLessonModel.folder_id, func.count(StudyLessonModel.id))
            .where(
                StudyLessonModel.user_id == user_id,
                StudyLessonModel.folder_id.is_not(None),
            )
            .group_by(StudyLessonModel.folder_id)
        )
        counts_map = {
            folder_id: int(count)
            for folder_id, count in (await self.db.execute(counts_stmt)).all()
            if folder_id is not None
        }
        return [
            LessonFolderResponse(
                id=folder.id,
                user_id=folder.user_id,
                name=folder.name,
                display_order=folder.display_order,
                lesson_count=counts_map.get(folder.id, 0),
                created_at=folder.created_at,
                updated_at=folder.updated_at,
            )
            for folder in folders
        ]

    async def create_folder(
        self,
        user_id: UUID,
        payload: LessonFolderCreateRequest,
    ) -> LessonFolderResponse:
        """Create a new lesson folder, rejecting duplicate names per user."""
        existing = (
            await self.db.execute(
                select(LessonFolderModel).where(
                    LessonFolderModel.user_id == user_id,
                    LessonFolderModel.name == payload.name,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "LESSON_FOLDER_ALREADY_EXISTS",
                    "message": f"A lesson folder named '{payload.name}' already exists.",
                },
            )

        folder = LessonFolderModel(
            user_id=user_id,
            name=payload.name,
            display_order=payload.display_order,
        )
        self.db.add(folder)
        await self.db.commit()
        await self.db.refresh(folder)
        return LessonFolderResponse(
            id=folder.id,
            user_id=folder.user_id,
            name=folder.name,
            display_order=folder.display_order,
            lesson_count=0,
            created_at=folder.created_at,
            updated_at=folder.updated_at,
        )

    async def update_folder(
        self,
        user_id: UUID,
        folder_id: UUID,
        payload: LessonFolderUpdateRequest,
    ) -> LessonFolderResponse:
        """Rename or reorder a user-owned lesson folder."""
        folder = await self._require_owned_folder(user_id=user_id, folder_id=folder_id)

        if payload.name is not None and payload.name != folder.name:
            dup = (
                await self.db.execute(
                    select(LessonFolderModel).where(
                        LessonFolderModel.user_id == user_id,
                        LessonFolderModel.name == payload.name,
                        LessonFolderModel.id != folder_id,
                    )
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "LESSON_FOLDER_ALREADY_EXISTS",
                        "message": f"A lesson folder named '{payload.name}' already exists.",
                    },
                )
            folder.name = payload.name

        if payload.display_order is not None:
            folder.display_order = payload.display_order

        folder.updated_at = datetime.now(UTC)
        await self.db.commit()
        await self.db.refresh(folder)
        lesson_count = await self._count_lessons_in_folder(user_id=user_id, folder_id=folder.id)
        return LessonFolderResponse(
            id=folder.id,
            user_id=folder.user_id,
            name=folder.name,
            display_order=folder.display_order,
            lesson_count=lesson_count,
            created_at=folder.created_at,
            updated_at=folder.updated_at,
        )

    async def delete_folder(self, user_id: UUID, folder_id: UUID) -> None:
        """Delete a lesson folder non-destructively (reassigns lessons to Uncategorized)."""
        folder = await self._require_owned_folder(user_id=user_id, folder_id=folder_id)

        # Explicitly detach lessons before deleting the folder to guarantee consistency
        # across both PostgreSQL and SQLite test runs.
        await self.db.execute(
            update(StudyLessonModel)
            .where(
                StudyLessonModel.user_id == user_id,
                StudyLessonModel.folder_id == folder_id,
            )
            .values(folder_id=None, updated_at=datetime.now(UTC))
        )
        await self.db.delete(folder)
        await self.db.commit()

    # ------------------------------------------------------------------
    # Study Lessons
    # ------------------------------------------------------------------

    async def list_lessons(
        self,
        user_id: UUID,
        folder_id: UUID | None = None,
        format_type: str | None = None,
        q: str | None = None,
    ) -> list[StudyLessonResponse]:
        """List user-owned study lessons with optional folder, format, and text filters."""
        stmt = select(StudyLessonModel).where(StudyLessonModel.user_id == user_id)

        if folder_id is not None:
            stmt = stmt.where(StudyLessonModel.folder_id == folder_id)
        if format_type is not None:
            stmt = stmt.where(StudyLessonModel.format_type == format_type)
        if q is not None and q.strip():
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    StudyLessonModel.title.ilike(pattern),
                    StudyLessonModel.markdown_content.ilike(pattern),
                )
            )

        stmt = stmt.order_by(
            StudyLessonModel.updated_at.desc(),
            StudyLessonModel.created_at.desc(),
        )
        lessons = (await self.db.execute(stmt)).scalars().all()
        if not lessons:
            return []

        folder_ids = {lesson.folder_id for lesson in lessons if lesson.folder_id is not None}
        folder_names: dict[UUID, str] = {}
        if folder_ids:
            folder_rows = (
                await self.db.execute(
                    select(LessonFolderModel.id, LessonFolderModel.name).where(
                        LessonFolderModel.user_id == user_id,
                        LessonFolderModel.id.in_(folder_ids),
                    )
                )
            ).all()
            folder_names = {fid: name for fid, name in folder_rows}

        return [
            self._to_lesson_response(
                lesson,
                folder_name=folder_names.get(lesson.folder_id) if lesson.folder_id else None,
            )
            for lesson in lessons
        ]

    async def create_lesson(
        self,
        user_id: UUID,
        payload: StudyLessonCreateRequest,
    ) -> StudyLessonResponse:
        """Create a saved study lesson, validating folder ownership when provided."""
        folder_name: str | None = None
        if payload.folder_id is not None:
            folder = await self._require_owned_folder(user_id=user_id, folder_id=payload.folder_id)
            folder_name = folder.name

        lesson = StudyLessonModel(
            user_id=user_id,
            folder_id=payload.folder_id,
            title=payload.title,
            format_type=payload.format_type,
            markdown_content=payload.markdown_content,
            source_note_ids=list(payload.source_note_ids),
            source_document_ids=list(payload.source_document_ids),
            source_attributions=list(payload.source_attributions),
        )
        self.db.add(lesson)
        await self.db.commit()
        await self.db.refresh(lesson)
        return self._to_lesson_response(lesson, folder_name=folder_name)

    async def get_lesson(self, user_id: UUID, lesson_id: UUID) -> StudyLessonResponse:
        """Fetch a single user-owned study lesson."""
        lesson = await self._require_owned_lesson(user_id=user_id, lesson_id=lesson_id)
        folder_name: str | None = None
        if lesson.folder_id is not None:
            folder = (
                await self.db.execute(
                    select(LessonFolderModel.name).where(
                        LessonFolderModel.id == lesson.folder_id,
                        LessonFolderModel.user_id == user_id,
                    )
                )
            ).scalar_one_or_none()
            folder_name = folder
        return self._to_lesson_response(lesson, folder_name=folder_name)

    async def update_lesson(
        self,
        user_id: UUID,
        lesson_id: UUID,
        payload: StudyLessonUpdateRequest,
    ) -> StudyLessonResponse:
        """Partially update a study lesson; supports explicit folder_id=None for Uncategorized."""
        lesson = await self._require_owned_lesson(user_id=user_id, lesson_id=lesson_id)
        fields_set = payload.model_fields_set

        if "folder_id" in fields_set:
            if payload.folder_id is not None:
                await self._require_owned_folder(user_id=user_id, folder_id=payload.folder_id)
            lesson.folder_id = payload.folder_id

        if "title" in fields_set and payload.title is not None:
            lesson.title = payload.title
        if "format_type" in fields_set and payload.format_type is not None:
            lesson.format_type = payload.format_type
        if "markdown_content" in fields_set and payload.markdown_content is not None:
            lesson.markdown_content = payload.markdown_content
        if "source_note_ids" in fields_set and payload.source_note_ids is not None:
            lesson.source_note_ids = list(payload.source_note_ids)
        if "source_document_ids" in fields_set and payload.source_document_ids is not None:
            lesson.source_document_ids = list(payload.source_document_ids)
        if "source_attributions" in fields_set and payload.source_attributions is not None:
            lesson.source_attributions = list(payload.source_attributions)

        lesson.updated_at = datetime.now(UTC)
        await self.db.commit()
        await self.db.refresh(lesson)

        folder_name: str | None = None
        if lesson.folder_id is not None:
            folder_name = (
                await self.db.execute(
                    select(LessonFolderModel.name).where(
                        LessonFolderModel.id == lesson.folder_id,
                        LessonFolderModel.user_id == user_id,
                    )
                )
            ).scalar_one_or_none()
        return self._to_lesson_response(lesson, folder_name=folder_name)

    async def delete_lesson(self, user_id: UUID, lesson_id: UUID) -> None:
        """Delete a user-owned study lesson."""
        lesson = await self._require_owned_lesson(user_id=user_id, lesson_id=lesson_id)
        await self.db.delete(lesson)
        await self.db.commit()
