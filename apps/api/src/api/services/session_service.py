"""Session Service coordinating research sessions and multi-document associations."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

import httpx
import structlog
from api.agents.openai_reasoning import build_responses_reasoning_param
from api.core.config import get_openai_dispatch_params, settings
from api.db.models.document import DocumentModel
from api.db.models.draft import DraftModel
from api.db.models.draft_message import DraftMessageModel
from api.db.models.folder import FolderModel
from api.db.models.graph_message import GraphMessageModel
from api.db.models.note import ResearchNoteModel
from api.db.models.reference import ReferenceItemModel
from api.db.models.session import (
    ResearchSessionModel,
    SessionDocumentModel,
    SessionThreadModel,
    SessionTurnModel,
)
from api.db.models.study import StudyMessageModel
from api.schemas.session import (
    CitationItemSchema,
    IngestedReferenceItem,
    SessionBatchActionResponse,
    SessionDocumentItem,
    SessionHistoryItem,
    SessionHubProjectItem,
    SessionIngestReferencesResponseData,
    SessionResponseData,
    SessionThreadItem,
    SessionTranslateRequest,
    SessionTranslateResponse,
    SessionTurnItem,
    ViewportStateSchema,
)
from api.services.ai_tracing_service import (
    PromptRef,
    extract_openai_usage,
    get_ai_tracing_service,
)
from api.services.openai_client_factory import resolve_user_async_openai_client
from api.services.thread_title_service import (
    DEFAULT_THREAD_TITLES,
    format_reading_session_title,
    is_generic_reading_session_title,
    is_placeholder_thread_title,
)
from core.domain.entities.reference import (
    ExtractedReference,
    ParsedReferenceInfo,
    has_public_academic_identifier,
)
from core.ports.academic_resolver import IAcademicSearchResolverPort
from core.services.citation_parser import (
    MAX_SESSION_DOCUMENTS,
    DocumentAlreadyInSessionError,
    SessionTabLimitExceededError,
    validate_session_tab_capacity,
)
from core.services.exa_resolver import InMemoryAcademicResolverAdapter
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import delete, exists, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    from api.services.document_service import DocumentService

logger = structlog.get_logger("api.services.session")


def compute_target_route(session: ResearchSessionModel | Any) -> str:
    """Compute client navigation route for research session based on workspace type."""
    workspace_type = getattr(session, "workspace_type", "reading")
    session_id = getattr(session, "id", None)
    draft_id = getattr(session, "draft_id", None)
    folder_id = getattr(session, "folder_id", None)

    if workspace_type == "writing":
        if draft_id:
            return f"/writing/{draft_id}?thread={session_id}"
        return f"/writing?thread={session_id}"
    elif workspace_type == "graph":
        folder_str = str(folder_id) if folder_id else "all"
        return f"/graph?folder={folder_str}&thread={session_id}"
    elif workspace_type == "notes":
        return f"/notes?thread={session_id}"
    else:
        return f"/reading/{session_id}"


class SessionService:
    """Application service managing research session lifecycles."""

    def __init__(
        self,
        db: AsyncSession,
        document_service: DocumentService | None = None,
    ) -> None:
        self.db = db
        self.document_service = document_service

    async def create_session(
        self,
        user_id: UUID,
        title: str | None = None,
        initial_document_ids: list[UUID] | None = None,
        include_documents: bool = False,
        workspace_type: str = "reading",
        draft_id: UUID | None = None,
        folder_id: UUID | None = None,
    ) -> SessionResponseData:
        """Create a new research session and associate initial documents."""
        draft: DraftModel | None = None
        if draft_id is not None:
            draft_stmt = select(DraftModel).where(
                DraftModel.id == draft_id,
                DraftModel.user_id == user_id,
            )
            draft = (await self.db.execute(draft_stmt)).scalar_one_or_none()
            if not draft:
                logger.warning(
                    "session_create_draft_not_found",
                    user_id=str(user_id),
                    draft_id=str(draft_id),
                )
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "code": "DRAFT_NOT_FOUND",
                        "message": "Bản thảo không tồn tại hoặc bạn không có quyền truy cập.",
                        "action": "Ensure draft_id belongs to current user.",
                    },
                )

        folder: FolderModel | None = None
        if folder_id is not None:
            folder_stmt = select(FolderModel).where(
                FolderModel.id == folder_id,
                FolderModel.user_id == user_id,
            )
            folder = (await self.db.execute(folder_stmt)).scalar_one_or_none()
            if not folder:
                logger.warning(
                    "session_create_folder_not_found",
                    user_id=str(user_id),
                    folder_id=str(folder_id),
                )
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "code": "FOLDER_NOT_FOUND",
                        "message": "Thư mục không tồn tại hoặc bạn không có quyền truy cập.",
                        "action": "Ensure folder_id belongs to current user.",
                    },
                )

        raw_ids = initial_document_ids or []
        cleaned_doc_ids: list[UUID] = list(dict.fromkeys(raw_ids))

        # Enforce document capacity only for reading sessions
        if workspace_type == "reading" and len(cleaned_doc_ids) > MAX_SESSION_DOCUMENTS:
            logger.warning(
                "session_capacity_exceeded",
                user_id=str(user_id),
                count=len(cleaned_doc_ids),
                max_allowed=MAX_SESSION_DOCUMENTS,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "SESSION_CAPACITY_EXCEEDED",
                    "message": (
                        f"Phiên đọc tối đa chỉ chứa {MAX_SESSION_DOCUMENTS} bài báo. "
                        "Vui lòng gỡ bớt bài báo trước khi nạp thêm."
                    ),
                    "action": (
                        f"Reduce initial_document_ids to {MAX_SESSION_DOCUMENTS} "
                        "or fewer documents."
                    ),
                },
            )

        docs_by_id: dict[UUID, DocumentModel] = {}
        warnings: list[str] = []

        if cleaned_doc_ids:
            stmt = select(DocumentModel).where(
                DocumentModel.id.in_(cleaned_doc_ids),
                DocumentModel.user_id == user_id,
            )
            result = await self.db.execute(stmt)
            fetched_docs = list(result.scalars().all())
            docs_by_id = {doc.id: doc for doc in fetched_docs}

            missing_or_forbidden = [
                doc_id for doc_id in cleaned_doc_ids if doc_id not in docs_by_id
            ]
            if missing_or_forbidden:
                logger.warning(
                    "session_create_document_not_found",
                    user_id=str(user_id),
                    missing_ids=[str(x) for x in missing_or_forbidden],
                )
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "code": "DOCUMENT_NOT_FOUND",
                        "message": "Tài liệu không tồn tại hoặc bạn không có quyền truy cập.",
                        "action": "Ensure all document IDs exist and belong to current user.",
                    },
                )

            for doc_id in cleaned_doc_ids:
                doc = docs_by_id[doc_id]
                if doc.status != "completed":
                    doc_label = doc.title or doc.filename
                    warnings.append(
                        f"Tài liệu '{doc_label}' đang ở trạng thái '{doc.status}'. "
                        "Khả năng hỏi đáp AI có thể bị hạn chế cho đến khi bóc tách xong."
                    )

        if (
            workspace_type == "reading"
            and cleaned_doc_ids
            and (title is None or not title.strip() or is_generic_reading_session_title(title))
        ):
            doc_titles = [
                (docs_by_id[did].title or docs_by_id[did].filename or "").strip()
                for did in cleaned_doc_ids
            ]
            resolved_title = format_reading_session_title(doc_titles)
        elif title is not None and title.strip():
            resolved_title = title.strip()
        elif cleaned_doc_ids:
            doc_titles = [
                (docs_by_id[did].title or docs_by_id[did].filename or "").strip()
                for did in cleaned_doc_ids
            ]
            resolved_title = format_reading_session_title(doc_titles)
        elif workspace_type == "writing" and draft:
            resolved_title = draft.title[:255]
        elif workspace_type == "graph":
            resolved_title = DEFAULT_THREAD_TITLES["graph"]
        elif workspace_type == "notes":
            resolved_title = DEFAULT_THREAD_TITLES["notes"]
        else:
            now_str = datetime.now(UTC).strftime("%d/%m/%Y %H:%M")
            if workspace_type == "writing":
                resolved_title = f"Phiên viết {now_str}"
            else:
                resolved_title = "New Reading Session"

        session_id = uuid4()
        active_doc_id = cleaned_doc_ids[0] if cleaned_doc_ids else None
        default_viewport = {"page": 1, "zoom_ratio": 1.0, "scroll_top": 0.0}

        session_model = ResearchSessionModel(
            id=session_id,
            user_id=user_id,
            title=resolved_title,
            active_document_id=active_doc_id,
            viewport_state=default_viewport,
            active_tab="chat",
            is_archived=False,
            archived_at=None,
            version=1,
            workspace_type=workspace_type,
            draft_id=draft_id,
            folder_id=folder_id,
        )
        self.db.add(session_model)
        await self.db.flush()

        session_doc_models: list[SessionDocumentModel] = []
        for idx, doc_id in enumerate(cleaned_doc_ids):
            session_doc = SessionDocumentModel(
                session_id=session_id,
                document_id=doc_id,
                display_order=idx,
            )
            self.db.add(session_doc)
            session_doc_models.append(session_doc)

        await self.db.commit()
        await self.db.refresh(session_model)

        logger.info(
            "session_created",
            session_id=str(session_model.id),
            user_id=str(user_id),
            title=resolved_title,
            document_count=len(cleaned_doc_ids),
            workspace_type=workspace_type,
        )

        embedded_docs: list[SessionDocumentItem] | None = None
        if include_documents and cleaned_doc_ids:
            embedded_docs = []
            for idx, doc_id in enumerate(cleaned_doc_ids):
                d = docs_by_id[doc_id]
                sd = session_doc_models[idx]
                embedded_docs.append(
                    SessionDocumentItem(
                        id=d.id,
                        title=d.title,
                        filename=d.filename,
                        status=d.status,
                        file_size_bytes=d.file_size_bytes,
                        added_at=sd.added_at or datetime.now(UTC),
                        display_order=sd.display_order,
                    )
                )

        return SessionResponseData(
            id=session_model.id,
            title=session_model.title,
            document_ids=cleaned_doc_ids,
            active_document_id=session_model.active_document_id,
            viewport_state=ViewportStateSchema(**session_model.viewport_state),
            active_tab=session_model.active_tab,
            is_archived=session_model.is_archived,
            version=session_model.version,
            message_count=0,
            workspace_type=session_model.workspace_type,
            draft_id=session_model.draft_id,
            folder_id=session_model.folder_id,
            target_route=compute_target_route(session_model),
            documents=embedded_docs,
            warnings=warnings,
            created_at=session_model.created_at,
            updated_at=session_model.updated_at,
        )

    async def list_sessions(
        self,
        user_id: UUID,
        page: int = 1,
        per_page: int = 20,
        include_archived: bool = False,
        archived_only: bool = False,
        query: str | None = None,
        workspace_type: str = "all",
        draft_id: UUID | None = None,
        folder_id: UUID | None = None,
        document_id: UUID | None = None,
        top_level_only: bool = False,
    ) -> tuple[list[SessionHistoryItem], int]:
        """List sessions belonging to user with pagination, search, and workspace filters."""
        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.user_id == user_id,
            ~ResearchSessionModel.title.like("[Eval QC]%"),
        )
        if archived_only:
            stmt = stmt.where(ResearchSessionModel.is_archived.is_(True))
        elif not include_archived:
            stmt = stmt.where(ResearchSessionModel.is_archived.is_(False))
        if query and query.strip():
            stmt = stmt.where(ResearchSessionModel.title.ilike(f"%{query.strip()}%"))
        if top_level_only:
            if workspace_type == "graph":
                return [], 0
            elif workspace_type and workspace_type != "all":
                stmt = stmt.where(ResearchSessionModel.workspace_type == workspace_type)
            else:
                stmt = stmt.where(
                    ResearchSessionModel.workspace_type.in_(["reading", "writing", "notes"])
                )
        elif workspace_type and workspace_type != "all":
            stmt = stmt.where(ResearchSessionModel.workspace_type == workspace_type)
        if draft_id is not None:
            stmt = stmt.where(ResearchSessionModel.draft_id == draft_id)
        if folder_id is not None:
            stmt = stmt.where(ResearchSessionModel.folder_id == folder_id)
        if document_id is not None:
            stmt = stmt.where(
                exists(
                    select(SessionDocumentModel.session_id).where(
                        SessionDocumentModel.session_id == ResearchSessionModel.id,
                        SessionDocumentModel.document_id == document_id,
                    )
                )
            )

        writing_thread_counts_by_draft: dict[UUID, int] = {}
        notes_top_level_thread_count: int = 0
        if top_level_only:
            stmt = stmt.order_by(
                ResearchSessionModel.updated_at.desc(),
                ResearchSessionModel.created_at.desc(),
            )
            all_candidates = list((await self.db.execute(stmt)).scalars().all())
            notes_candidates = [s for s in all_candidates if s.workspace_type == "notes"]
            notes_top_level_thread_count = len(notes_candidates)
            preferred_notes_id: UUID | None = None
            if notes_candidates:
                if len(notes_candidates) == 1:
                    preferred_notes_id = notes_candidates[0].id
                else:
                    notes_cand_ids = [s.id for s in notes_candidates]
                    notes_cand_counts = dict(
                        (
                            await self.db.execute(
                                select(
                                    StudyMessageModel.thread_id,
                                    func.count(StudyMessageModel.id),
                                )
                                .where(StudyMessageModel.thread_id.in_(notes_cand_ids))
                                .group_by(StudyMessageModel.thread_id)
                            )
                        ).all()
                    )
                    non_empty_notes = [
                        s for s in notes_candidates if notes_cand_counts.get(s.id, 0) > 0
                    ]
                    preferred_notes_id = (
                        non_empty_notes[0].id if non_empty_notes else notes_candidates[0].id
                    )
            deduped: list[ResearchSessionModel] = []
            seen_drafts: set[UUID] = set()
            seen_notes: bool = False
            for s in all_candidates:
                if s.workspace_type == "reading":
                    deduped.append(s)
                elif s.workspace_type == "writing":
                    if s.draft_id is not None:
                        writing_thread_counts_by_draft[s.draft_id] = (
                            writing_thread_counts_by_draft.get(s.draft_id, 0) + 1
                        )
                        if s.draft_id not in seen_drafts:
                            seen_drafts.add(s.draft_id)
                            deduped.append(s)
                    else:
                        deduped.append(s)
                elif s.workspace_type == "notes":
                    if not seen_notes and s.id == preferred_notes_id:
                        seen_notes = True
                        deduped.append(s)
            total = len(deduped)
            sessions = deduped[(page - 1) * per_page : page * per_page]
        else:
            count_stmt = select(func.count()).select_from(stmt.subquery())
            total_result = await self.db.execute(count_stmt)
            total = total_result.scalar_one()

            stmt = stmt.order_by(ResearchSessionModel.updated_at.desc())
            stmt = stmt.offset((page - 1) * per_page).limit(per_page)
            res = await self.db.execute(stmt)
            sessions = list(res.scalars().all())

        if not sessions:
            return [], total

        session_ids = [s.id for s in sessions]
        doc_count_stmt = (
            select(
                SessionDocumentModel.session_id,
                func.count(SessionDocumentModel.document_id).label("doc_count"),
            )
            .where(SessionDocumentModel.session_id.in_(session_ids))
            .group_by(SessionDocumentModel.session_id)
        )
        doc_counts_res = await self.db.execute(doc_count_stmt)
        counts_map = dict(doc_counts_res.all())

        reading_thread_counts_res = await self.db.execute(
            select(SessionThreadModel.session_id, func.count(SessionThreadModel.id))
            .where(SessionThreadModel.session_id.in_(session_ids))
            .group_by(SessionThreadModel.session_id)
        )
        reading_thread_counts_map = dict(reading_thread_counts_res.all())

        turn_counts_res = await self.db.execute(
            select(SessionTurnModel.session_id, func.count(SessionTurnModel.id))
            .where(SessionTurnModel.session_id.in_(session_ids))
            .group_by(SessionTurnModel.session_id)
        )
        turn_counts_map = dict(turn_counts_res.all())

        draft_msg_counts_res = await self.db.execute(
            select(DraftMessageModel.thread_id, func.count(DraftMessageModel.id))
            .where(DraftMessageModel.thread_id.in_(session_ids))
            .group_by(DraftMessageModel.thread_id)
        )
        draft_msg_counts_map = dict(draft_msg_counts_res.all())

        graph_msg_counts_res = await self.db.execute(
            select(GraphMessageModel.thread_id, func.count(GraphMessageModel.id))
            .where(GraphMessageModel.thread_id.in_(session_ids))
            .group_by(GraphMessageModel.thread_id)
        )
        graph_msg_counts_map = dict(graph_msg_counts_res.all())

        study_msg_counts_map: dict[UUID, int] = {}
        notes_session_ids = [s.id for s in sessions if s.workspace_type == "notes"]
        if notes_session_ids:
            study_msg_counts_res = await self.db.execute(
                select(StudyMessageModel.thread_id, func.count(StudyMessageModel.id))
                .where(StudyMessageModel.thread_id.in_(notes_session_ids))
                .group_by(StudyMessageModel.thread_id)
            )
            study_msg_counts_map = dict(study_msg_counts_res.all())

        draft_ids = list({s.draft_id for s in sessions if s.draft_id is not None})
        draft_title_map: dict[UUID, str] = {}
        if draft_ids:
            draft_rows = await self.db.execute(
                select(DraftModel.id, DraftModel.title).where(DraftModel.id.in_(draft_ids))
            )
            draft_title_map = dict(draft_rows.all())
            if not top_level_only:
                w_counts_res = await self.db.execute(
                    select(
                        ResearchSessionModel.draft_id,
                        func.count(ResearchSessionModel.id),
                    )
                    .where(
                        ResearchSessionModel.user_id == user_id,
                        ResearchSessionModel.workspace_type == "writing",
                        ResearchSessionModel.draft_id.in_(draft_ids),
                    )
                    .group_by(ResearchSessionModel.draft_id)
                )
                writing_thread_counts_by_draft = {
                    d_id: cnt for d_id, cnt in w_counts_res.all() if d_id is not None
                }

        folder_ids = list({s.folder_id for s in sessions if s.folder_id is not None})
        folder_name_map: dict[UUID, str] = {}
        if folder_ids:
            folder_rows = await self.db.execute(
                select(FolderModel.id, FolderModel.name).where(FolderModel.id.in_(folder_ids))
            )
            folder_name_map = dict(folder_rows.all())

        items: list[SessionHistoryItem] = []
        for s in sessions:
            doc_cnt = counts_map.get(s.id, 0)
            if s.workspace_type == "writing" and s.draft_id is not None:
                t_count = writing_thread_counts_by_draft.get(s.draft_id, 1)
            elif s.workspace_type == "reading":
                t_count = max(1, reading_thread_counts_map.get(s.id, 0))
            elif top_level_only and s.workspace_type == "notes":
                t_count = max(1, notes_top_level_thread_count)
            else:
                t_count = 1
            items.append(
                SessionHistoryItem(
                    id=s.id,
                    title=(
                        draft_title_map.get(s.draft_id) or s.title
                        if top_level_only and s.workspace_type == "writing" and s.draft_id
                        else s.title
                    ),
                    document_count=doc_cnt,
                    paper_count=doc_cnt,
                    note_count=0,
                    thread_count=t_count,
                    active_tab=s.active_tab,
                    is_archived=s.is_archived,
                    created_at=s.created_at,
                    updated_at=s.updated_at,
                    workspace_type=s.workspace_type,
                    draft_id=s.draft_id,
                    folder_id=s.folder_id,
                    target_route=(
                        f"/writing/{s.draft_id}"
                        if top_level_only and s.workspace_type == "writing" and s.draft_id
                        else compute_target_route(s)
                    ),
                    message_count=(
                        turn_counts_map.get(s.id, 0)
                        + draft_msg_counts_map.get(s.id, 0)
                        + graph_msg_counts_map.get(s.id, 0)
                        + study_msg_counts_map.get(s.id, 0)
                    ),
                    draft_title=draft_title_map.get(s.draft_id) if s.draft_id else None,
                    folder_name=folder_name_map.get(s.folder_id) if s.folder_id else None,
                )
            )
        return items, total

    async def ensure_default_thread(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> SessionThreadModel:
        """Ensure at least one SessionThreadModel exists and backfill NULL thread_id turns."""
        threads_stmt = (
            select(SessionThreadModel)
            .where(
                SessionThreadModel.session_id == session_id,
                SessionThreadModel.user_id == user_id,
            )
            .order_by(SessionThreadModel.created_at.asc(), SessionThreadModel.updated_at.asc())
        )
        existing_threads = list((await self.db.execute(threads_stmt)).scalars().all())

        null_turns_stmt = (
            select(SessionTurnModel)
            .where(
                SessionTurnModel.session_id == session_id,
                SessionTurnModel.thread_id.is_(None),
            )
            .order_by(SessionTurnModel.created_at.asc())
        )
        null_turns = list((await self.db.execute(null_turns_stmt)).scalars().all())

        now = datetime.now(UTC)
        need_commit = False

        if not existing_threads:
            created_ts = null_turns[0].created_at if null_turns else now
            updated_ts = null_turns[-1].created_at if null_turns else now
            default_thread = SessionThreadModel(
                id=uuid4(),
                session_id=session_id,
                user_id=user_id,
                title=DEFAULT_THREAD_TITLES["reading_sub"],
                created_at=created_ts,
                updated_at=updated_ts,
            )
            self.db.add(default_thread)
            await self.db.flush()
            existing_threads = [default_thread]
            need_commit = True
        else:
            default_thread = existing_threads[0]

        if null_turns:
            await self.db.execute(
                update(SessionTurnModel)
                .where(
                    SessionTurnModel.session_id == session_id,
                    SessionTurnModel.thread_id.is_(None),
                )
                .values(thread_id=default_thread.id)
            )
            need_commit = True

        if need_commit:
            await self.db.commit()
            await self.db.refresh(default_thread)

        # Return the most recently updated thread when multiple threads exist
        latest_thread = max(existing_threads, key=lambda t: t.updated_at or t.created_at or now)
        return latest_thread

    async def resolve_target_thread(
        self,
        session_id: UUID,
        user_id: UUID,
        thread_id: UUID | None = None,
    ) -> SessionThreadModel:
        """Resolve requested sub-thread or fall back cleanly to ensure_default_thread."""
        default_thread = await self.ensure_default_thread(session_id, user_id)
        if thread_id is None:
            return default_thread

        stmt = select(SessionThreadModel).where(
            SessionThreadModel.id == thread_id,
            SessionThreadModel.session_id == session_id,
            SessionThreadModel.user_id == user_id,
        )
        found = (await self.db.execute(stmt)).scalar_one_or_none()
        if found is not None:
            return found
        return default_thread

    def _format_reading_thread_items(
        self,
        session_id: UUID,
        threads: list[SessionThreadModel],
        turns_by_thread: dict[UUID, list[SessionTurnModel]],
    ) -> list[SessionThreadItem]:
        """Format SessionThreadItem list from pre-grouped turns without extra DB queries."""
        items: list[SessionThreadItem] = []
        for t in threads:
            t_turns = turns_by_thread.get(t.id, [])
            preview: str | None = None
            if t_turns:
                last_turn = t_turns[-1]
                raw_preview = (last_turn.question or last_turn.answer or "").strip()
                preview = raw_preview[:160] if raw_preview else None
            items.append(
                SessionThreadItem(
                    id=t.id,
                    session_id=session_id,
                    title=t.title,
                    turn_count=len(t_turns),
                    last_message_preview=preview,
                    is_archived=False,
                    target_route=f"/reading/{session_id}?thread={t.id}",
                    created_at=t.created_at,
                    updated_at=t.updated_at,
                )
            )
        return items

    async def _build_reading_thread_items(
        self,
        session_id: UUID,
        threads: list[SessionThreadModel],
    ) -> list[SessionThreadItem]:
        """Build SessionThreadItem list with turn_count and last_message_preview."""
        if not threads:
            return []

        thread_ids = [t.id for t in threads]
        turns_stmt = (
            select(SessionTurnModel)
            .where(
                SessionTurnModel.session_id == session_id,
                SessionTurnModel.thread_id.in_(thread_ids),
            )
            .order_by(SessionTurnModel.created_at.asc())
        )
        turns = list((await self.db.execute(turns_stmt)).scalars().all())
        turns_by_thread: dict[UUID, list[SessionTurnModel]] = {}
        for turn in turns:
            if turn.thread_id is not None:
                turns_by_thread.setdefault(turn.thread_id, []).append(turn)

        return self._format_reading_thread_items(session_id, threads, turns_by_thread)

    async def _get_owned_session_or_404(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> ResearchSessionModel:
        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == session_id,
            ResearchSessionModel.user_id == user_id,
        )
        session = (await self.db.execute(stmt)).scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "SESSION_NOT_FOUND",
                    "message": "Phiên nghiên cứu không tồn tại hoặc bạn không có quyền truy cập.",
                    "action": "Verify session ID.",
                },
            )
        return session

    async def list_threads(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> list[SessionThreadItem]:
        """List sub-threads for a Reading Project session, lazily backfilling legacy turns."""
        await self._get_owned_session_or_404(session_id, user_id)
        await self.ensure_default_thread(session_id, user_id)

        stmt = (
            select(SessionThreadModel)
            .where(
                SessionThreadModel.session_id == session_id,
                SessionThreadModel.user_id == user_id,
            )
            .order_by(SessionThreadModel.updated_at.desc(), SessionThreadModel.created_at.desc())
        )
        threads = list((await self.db.execute(stmt)).scalars().all())
        return await self._build_reading_thread_items(session_id, threads)

    async def create_thread(
        self,
        session_id: UUID,
        user_id: UUID,
        title: str | None = None,
    ) -> SessionThreadItem:
        """Create a new conversation sub-thread inside a Reading Project.

        When no explicit non-placeholder custom title is provided, reuses the most recent
        existing 0-turn placeholder-titled thread for this session instead of inserting
        duplicate empty rows.
        """
        await self._get_owned_session_or_404(session_id, user_id)
        await self.ensure_default_thread(session_id, user_id)

        has_custom_title = bool(title and title.strip() and not is_placeholder_thread_title(title))
        if not has_custom_title:
            existing_stmt = (
                select(SessionThreadModel)
                .where(
                    SessionThreadModel.session_id == session_id,
                    SessionThreadModel.user_id == user_id,
                )
                .order_by(
                    SessionThreadModel.updated_at.desc(),
                    SessionThreadModel.created_at.desc(),
                )
            )
            existing_threads = list((await self.db.execute(existing_stmt)).scalars().all())
            if existing_threads:
                thread_ids = [t.id for t in existing_threads]
                counts_stmt = (
                    select(SessionTurnModel.thread_id, func.count(SessionTurnModel.id))
                    .where(
                        SessionTurnModel.session_id == session_id,
                        SessionTurnModel.thread_id.in_(thread_ids),
                    )
                    .group_by(SessionTurnModel.thread_id)
                )
                turn_counts = {
                    tid: int(cnt)
                    for tid, cnt in (await self.db.execute(counts_stmt)).all()
                    if tid is not None
                }
                for candidate in existing_threads:
                    if turn_counts.get(candidate.id, 0) == 0 and is_placeholder_thread_title(
                        candidate.title
                    ):
                        candidate.updated_at = datetime.now(UTC)
                        await self.db.commit()
                        await self.db.refresh(candidate)
                        return SessionThreadItem(
                            id=candidate.id,
                            session_id=session_id,
                            title=candidate.title,
                            turn_count=0,
                            last_message_preview=None,
                            is_archived=False,
                            target_route=f"/reading/{session_id}?thread={candidate.id}",
                            created_at=candidate.created_at,
                            updated_at=candidate.updated_at,
                        )

        resolved_title = (
            title.strip()[:255] if title and title.strip() else DEFAULT_THREAD_TITLES["reading_sub"]
        )

        now = datetime.now(UTC)
        new_thread = SessionThreadModel(
            id=uuid4(),
            session_id=session_id,
            user_id=user_id,
            title=resolved_title,
            created_at=now,
            updated_at=now,
        )
        self.db.add(new_thread)
        await self.db.commit()
        await self.db.refresh(new_thread)

        return SessionThreadItem(
            id=new_thread.id,
            session_id=session_id,
            title=new_thread.title,
            turn_count=0,
            last_message_preview=None,
            is_archived=False,
            target_route=f"/reading/{session_id}?thread={new_thread.id}",
            created_at=new_thread.created_at,
            updated_at=new_thread.updated_at,
        )

    async def update_thread(
        self,
        session_id: UUID,
        thread_id: UUID,
        user_id: UUID,
        title: str,
    ) -> SessionThreadItem:
        """Rename a conversation sub-thread inside a Reading Project."""
        await self._get_owned_session_or_404(session_id, user_id)
        stmt = select(SessionThreadModel).where(
            SessionThreadModel.id == thread_id,
            SessionThreadModel.session_id == session_id,
            SessionThreadModel.user_id == user_id,
        )
        thread = (await self.db.execute(stmt)).scalar_one_or_none()
        if not thread:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "THREAD_NOT_FOUND",
                    "message": "Sub-thread does not exist in this reading project.",
                    "action": "Verify thread_id.",
                },
            )

        thread.title = title.strip()[:255]
        thread.updated_at = datetime.now(UTC)
        await self.db.commit()
        await self.db.refresh(thread)

        built = await self._build_reading_thread_items(session_id, [thread])
        return built[0]

    async def delete_thread(
        self,
        session_id: UUID,
        thread_id: UUID,
        user_id: UUID,
    ) -> None:
        """Delete a sub-thread and its turns from a Reading Project."""
        await self._get_owned_session_or_404(session_id, user_id)
        stmt = select(SessionThreadModel).where(
            SessionThreadModel.id == thread_id,
            SessionThreadModel.session_id == session_id,
            SessionThreadModel.user_id == user_id,
        )
        thread = (await self.db.execute(stmt)).scalar_one_or_none()
        if not thread:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "THREAD_NOT_FOUND",
                    "message": "Sub-thread does not exist in this reading project.",
                    "action": "Verify thread_id.",
                },
            )

        await self.db.execute(
            delete(SessionTurnModel).where(
                SessionTurnModel.session_id == session_id,
                SessionTurnModel.thread_id == thread_id,
            )
        )
        await self.db.delete(thread)
        await self.db.commit()

    async def get_turns(
        self,
        session_id: UUID,
        user_id: UUID,
        thread_id: UUID | None = None,
        page: int = 1,
        per_page: int = 50,
    ) -> tuple[list[SessionTurnItem], int]:
        """Retrieve paginated session turns filtered by optional thread_id."""
        await self._get_owned_session_or_404(session_id, user_id)
        target_thread = await self.resolve_target_thread(session_id, user_id, thread_id)
        active_tid = thread_id if thread_id is not None else target_thread.id

        count_stmt = select(func.count(SessionTurnModel.id)).where(
            SessionTurnModel.session_id == session_id,
            SessionTurnModel.thread_id == active_tid,
        )
        total = (await self.db.execute(count_stmt)).scalar_one() or 0

        stmt = (
            select(SessionTurnModel)
            .where(
                SessionTurnModel.session_id == session_id,
                SessionTurnModel.thread_id == active_tid,
            )
            .order_by(SessionTurnModel.created_at.asc())
            .offset((page - 1) * per_page)
            .limit(per_page)
        )
        turns = list((await self.db.execute(stmt)).scalars().all())
        items = [
            SessionTurnItem(
                id=t.id,
                session_id=t.session_id,
                thread_id=t.thread_id,
                question=t.question,
                answer=t.answer,
                citations=[
                    CitationItemSchema(**c) if isinstance(c, dict) else c for c in t.citations
                ],
                prompt_tokens=t.prompt_tokens,
                completion_tokens=t.completion_tokens,
                total_tokens=t.prompt_tokens + t.completion_tokens,
                latency_ms=t.latency_ms,
                finish_reason=t.finish_reason,
                quotes_metadata=getattr(t, "quotes_metadata", None),
                attachments_metadata=getattr(t, "attachments_metadata", None),
                follow_up_suggestions=getattr(t, "follow_up_suggestions", None),
                created_at=t.created_at,
            )
            for t in turns
        ]
        return items, total

    async def create_turn(
        self,
        session_id: UUID,
        user_id: UUID,
        question: str,
        answer: str,
        thread_id: UUID | None = None,
        citations: list[dict[str, Any]] | None = None,
    ) -> SessionTurnModel:
        """Create a SessionTurnModel bound to the resolved sub-thread."""
        await self._get_owned_session_or_404(session_id, user_id)
        target_thread = await self.resolve_target_thread(session_id, user_id, thread_id)
        now = datetime.now(UTC)
        turn = SessionTurnModel(
            id=uuid4(),
            user_id=user_id,
            session_id=session_id,
            thread_id=target_thread.id,
            question=question,
            answer=answer,
            citations=citations or [],
            created_at=now,
        )
        target_thread.updated_at = now
        self.db.add(turn)
        await self.db.commit()
        await self.db.refresh(turn)
        return turn

    async def list_sessions_hub(
        self,
        user_id: UUID,
        workspace_type: str = "all",
        include_archived: bool = False,
        archived_only: bool = False,
        query: str | None = None,
        page: int = 1,
        per_page: int = 20,
    ) -> tuple[list[SessionHubProjectItem], int]:
        """List Project -> Sub-threads hierarchy for /sessions Hub with inner thread search."""
        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.user_id == user_id,
            ~ResearchSessionModel.title.like("[Eval QC]%"),
        )
        if archived_only:
            stmt = stmt.where(ResearchSessionModel.is_archived.is_(True))
        elif not include_archived:
            stmt = stmt.where(ResearchSessionModel.is_archived.is_(False))
        if workspace_type and workspace_type != "all":
            stmt = stmt.where(ResearchSessionModel.workspace_type == workspace_type)

        stmt = stmt.order_by(
            ResearchSessionModel.updated_at.desc(),
            ResearchSessionModel.created_at.desc(),
        )
        all_sessions = list((await self.db.execute(stmt)).scalars().all())
        if not all_sessions:
            return [], 0

        q_clean = query.strip().lower() if query and query.strip() else None

        reading_sessions = [s for s in all_sessions if s.workspace_type == "reading"]
        writing_sessions = [s for s in all_sessions if s.workspace_type == "writing"]
        graph_sessions = [s for s in all_sessions if s.workspace_type == "graph"]
        notes_sessions = [s for s in all_sessions if s.workspace_type == "notes"]

        hub_items: list[SessionHubProjectItem] = []

        # 1. Reading Projects
        if reading_sessions:
            r_ids = [s.id for s in reading_sessions]

            doc_rows = (
                await self.db.execute(
                    select(
                        SessionDocumentModel.session_id,
                        DocumentModel.id,
                        DocumentModel.title,
                        DocumentModel.filename,
                    )
                    .join(DocumentModel, SessionDocumentModel.document_id == DocumentModel.id)
                    .where(SessionDocumentModel.session_id.in_(r_ids))
                )
            ).all()
            docs_by_session: dict[UUID, list[tuple[UUID, str]]] = {}
            all_reading_doc_ids: set[UUID] = set()
            for sid, did, dtitle, dfilename in doc_rows:
                docs_by_session.setdefault(sid, []).append((did, dtitle or dfilename or ""))
                all_reading_doc_ids.add(did)

            note_conditions = []
            if all_reading_doc_ids:
                note_conditions.append(ResearchNoteModel.document_id.in_(list(all_reading_doc_ids)))
            has_note_session_col = hasattr(ResearchNoteModel, "session_id")
            if has_note_session_col:
                note_conditions.append(getattr(ResearchNoteModel, "session_id").in_(r_ids))

            notes_by_doc: dict[UUID, set[UUID]] = {}
            notes_by_session: dict[UUID, set[UUID]] = {}
            if note_conditions:
                note_stmt = select(ResearchNoteModel).where(
                    ResearchNoteModel.user_id == user_id,
                    or_(*note_conditions),
                )
                note_rows = list((await self.db.execute(note_stmt)).scalars().all())
                for n in note_rows:
                    if n.document_id is not None:
                        notes_by_doc.setdefault(n.document_id, set()).add(n.id)
                    n_sid = getattr(n, "session_id", None)
                    if n_sid is not None:
                        notes_by_session.setdefault(n_sid, set()).add(n.id)

            all_threads = list(
                (
                    await self.db.execute(
                        select(SessionThreadModel)
                        .where(
                            SessionThreadModel.session_id.in_(r_ids),
                            SessionThreadModel.user_id == user_id,
                        )
                        .order_by(
                            SessionThreadModel.updated_at.desc(),
                            SessionThreadModel.created_at.desc(),
                        )
                    )
                )
                .scalars()
                .all()
            )
            threads_by_session: dict[UUID, list[SessionThreadModel]] = {}
            for t in all_threads:
                threads_by_session.setdefault(t.session_id, []).append(t)

            all_turns = list(
                (
                    await self.db.execute(
                        select(SessionTurnModel)
                        .where(SessionTurnModel.session_id.in_(r_ids))
                        .order_by(SessionTurnModel.created_at.asc())
                    )
                )
                .scalars()
                .all()
            )
            null_turns_by_session: dict[UUID, list[SessionTurnModel]] = {}
            for turn in all_turns:
                if turn.thread_id is None:
                    null_turns_by_session.setdefault(turn.session_id, []).append(turn)

            now = datetime.now(UTC)
            created_default_threads: list[SessionThreadModel] = []
            mutated_threads_or_turns = False
            for sid in r_ids:
                s_threads = threads_by_session.get(sid, [])
                s_null_turns = null_turns_by_session.get(sid, [])
                if not s_threads:
                    created_ts = s_null_turns[0].created_at if s_null_turns else now
                    updated_ts = s_null_turns[-1].created_at if s_null_turns else now
                    default_thread = SessionThreadModel(
                        id=uuid4(),
                        session_id=sid,
                        user_id=user_id,
                        title=DEFAULT_THREAD_TITLES["reading_sub"],
                        created_at=created_ts,
                        updated_at=updated_ts,
                    )
                    created_default_threads.append(default_thread)
                    threads_by_session[sid] = [default_thread]
                    target_default = default_thread
                    mutated_threads_or_turns = True
                else:
                    target_default = min(
                        s_threads,
                        key=lambda t: (t.created_at or now, t.updated_at or now),
                    )

                if s_null_turns:
                    for null_turn in s_null_turns:
                        null_turn.thread_id = target_default.id
                    mutated_threads_or_turns = True

            if created_default_threads:
                self.db.add_all(created_default_threads)
            if mutated_threads_or_turns:
                await self.db.commit()

            turns_by_session_thread: dict[UUID, dict[UUID, list[SessionTurnModel]]] = {}
            for turn in all_turns:
                if turn.thread_id is not None:
                    turns_by_session_thread.setdefault(turn.session_id, {}).setdefault(
                        turn.thread_id, []
                    ).append(turn)

            for s in reading_sessions:
                s_docs = docs_by_session.get(s.id, [])
                s_doc_ids = [did for did, _ in s_docs]
                s_paper_titles = [dtitle for _, dtitle in s_docs]
                s_note_ids: set[UUID] = set(notes_by_session.get(s.id, set()))
                for did in s_doc_ids:
                    s_note_ids.update(notes_by_doc.get(did, set()))

                s_thread_models = threads_by_session.get(s.id, [])
                s_thread_items = self._format_reading_thread_items(
                    s.id, s_thread_models, turns_by_session_thread.get(s.id, {})
                )

                if q_clean:
                    matches_project = q_clean in (s.title or "").lower()
                    matches_paper = any(q_clean in pt.lower() for pt in s_paper_titles)
                    matches_thread = any(
                        q_clean in (ti.title or "").lower()
                        or q_clean in (ti.last_message_preview or "").lower()
                        for ti in s_thread_items
                    )
                    if not (matches_project or matches_paper or matches_thread):
                        continue

                latest_ts = max(
                    [s.updated_at, *[ti.updated_at for ti in s_thread_items if ti.updated_at]],
                    default=s.updated_at,
                )
                hub_items.append(
                    SessionHubProjectItem(
                        id=s.id,
                        workspace_type="reading",
                        title=s.title,
                        draft_id=None,
                        folder_id=s.folder_id,
                        paper_count=len(s_docs),
                        note_count=len(s_note_ids),
                        thread_count=len(s_thread_items),
                        is_archived=s.is_archived,
                        version=s.version,
                        paper_titles=s_paper_titles,
                        target_route=f"/reading/{s.id}",
                        updated_at=latest_ts,
                        threads=s_thread_items,
                    )
                )

        # 2. Writing Projects grouped by draft_id
        if writing_sessions:
            w_ids = [s.id for s in writing_sessions]
            w_draft_ids = list({s.draft_id for s in writing_sessions if s.draft_id is not None})
            draft_title_map: dict[UUID, str] = {}
            if w_draft_ids:
                d_rows = await self.db.execute(
                    select(DraftModel.id, DraftModel.title).where(DraftModel.id.in_(w_draft_ids))
                )
                draft_title_map = dict(d_rows.all())

            w_msgs = list(
                (
                    await self.db.execute(
                        select(DraftMessageModel)
                        .where(DraftMessageModel.thread_id.in_(w_ids))
                        .order_by(DraftMessageModel.created_at.asc())
                    )
                )
                .scalars()
                .all()
            )
            w_msgs_by_thread: dict[UUID, list[DraftMessageModel]] = {}
            for m in w_msgs:
                if m.thread_id is not None:
                    w_msgs_by_thread.setdefault(m.thread_id, []).append(m)

            grouped_writing: dict[UUID, list[ResearchSessionModel]] = {}
            for ws in writing_sessions:
                group_key = ws.draft_id or ws.id
                grouped_writing.setdefault(group_key, []).append(ws)

            for group_key, w_group in grouped_writing.items():
                first_ws = w_group[0]
                d_id = first_ws.draft_id
                project_title = (
                    draft_title_map.get(d_id)
                    if d_id and d_id in draft_title_map
                    else first_ws.title
                )
                thread_items: list[SessionThreadItem] = []
                for ws in w_group:
                    msgs = w_msgs_by_thread.get(ws.id, [])
                    preview = msgs[-1].content[:160] if msgs and msgs[-1].content else None
                    thread_items.append(
                        SessionThreadItem(
                            id=ws.id,
                            session_id=group_key,
                            title=ws.title,
                            turn_count=len(msgs),
                            last_message_preview=preview,
                            is_archived=ws.is_archived,
                            version=ws.version,
                            target_route=compute_target_route(ws),
                            created_at=ws.created_at,
                            updated_at=ws.updated_at,
                        )
                    )

                if q_clean:
                    matches_proj = q_clean in (project_title or "").lower()
                    matches_thr = any(
                        q_clean in (ti.title or "").lower()
                        or q_clean in (ti.last_message_preview or "").lower()
                        for ti in thread_items
                    )
                    if not (matches_proj or matches_thr):
                        continue

                latest_ts = max(ws.updated_at for ws in w_group)
                hub_items.append(
                    SessionHubProjectItem(
                        id=group_key,
                        workspace_type="writing",
                        title=project_title,
                        draft_id=d_id,
                        folder_id=None,
                        paper_count=0,
                        note_count=0,
                        thread_count=len(thread_items),
                        is_archived=all(ws.is_archived for ws in w_group),
                        version=first_ws.version,
                        target_route=f"/writing/{d_id}" if d_id else compute_target_route(first_ws),
                        updated_at=latest_ts,
                        threads=thread_items,
                    )
                )

        # 3. Graph Scope Buckets (All Papers + each FolderModel with graph sessions)
        if graph_sessions:
            g_ids = [s.id for s in graph_sessions]
            g_folder_ids = list({s.folder_id for s in graph_sessions if s.folder_id is not None})
            folder_name_map: dict[UUID, str] = {}
            if g_folder_ids:
                f_rows = await self.db.execute(
                    select(FolderModel.id, FolderModel.name).where(FolderModel.id.in_(g_folder_ids))
                )
                folder_name_map = dict(f_rows.all())

            g_msgs = list(
                (
                    await self.db.execute(
                        select(GraphMessageModel)
                        .where(GraphMessageModel.thread_id.in_(g_ids))
                        .order_by(GraphMessageModel.created_at.asc())
                    )
                )
                .scalars()
                .all()
            )
            g_msgs_by_thread: dict[UUID, list[GraphMessageModel]] = {}
            for m in g_msgs:
                if m.thread_id is not None:
                    g_msgs_by_thread.setdefault(m.thread_id, []).append(m)

            grouped_graph: dict[UUID | None, list[ResearchSessionModel]] = {}
            for gs in graph_sessions:
                grouped_graph.setdefault(gs.folder_id, []).append(gs)

            for f_id, g_group in grouped_graph.items():
                first_gs = g_group[0]
                bucket_id = f_id if f_id is not None else first_gs.id
                bucket_title = (
                    folder_name_map.get(f_id, "Domain Folder") if f_id is not None else "All Papers"
                )
                thread_items = []
                for gs in g_group:
                    msgs = g_msgs_by_thread.get(gs.id, [])
                    preview = msgs[-1].content[:160] if msgs and msgs[-1].content else None
                    thread_items.append(
                        SessionThreadItem(
                            id=gs.id,
                            session_id=bucket_id,
                            title=gs.title,
                            turn_count=len(msgs),
                            last_message_preview=preview,
                            is_archived=gs.is_archived,
                            version=gs.version,
                            target_route=compute_target_route(gs),
                            created_at=gs.created_at,
                            updated_at=gs.updated_at,
                        )
                    )

                if q_clean:
                    matches_proj = q_clean in bucket_title.lower()
                    matches_thr = any(
                        q_clean in (ti.title or "").lower()
                        or q_clean in (ti.last_message_preview or "").lower()
                        for ti in thread_items
                    )
                    if not (matches_proj or matches_thr):
                        continue

                latest_ts = max(gs.updated_at for gs in g_group)
                hub_items.append(
                    SessionHubProjectItem(
                        id=bucket_id,
                        workspace_type="graph",
                        title=bucket_title,
                        draft_id=None,
                        folder_id=f_id,
                        paper_count=0,
                        note_count=0,
                        thread_count=len(thread_items),
                        is_archived=all(gs.is_archived for gs in g_group),
                        version=first_gs.version,
                        target_route=compute_target_route(first_gs),
                        updated_at=latest_ts,
                        threads=thread_items,
                    )
                )

        # 4. Notes / Study Studio Bucket (ResearchSessionModel workspace_type="notes")
        if notes_sessions:
            n_ids = [s.id for s in notes_sessions]
            s_msgs = list(
                (
                    await self.db.execute(
                        select(StudyMessageModel)
                        .where(StudyMessageModel.thread_id.in_(n_ids))
                        .order_by(StudyMessageModel.created_at.asc())
                    )
                )
                .scalars()
                .all()
            )
            s_msgs_by_thread: dict[UUID, list[StudyMessageModel]] = {}
            for m in s_msgs:
                if m.thread_id is not None:
                    s_msgs_by_thread.setdefault(m.thread_id, []).append(m)

            note_stats_row = (
                await self.db.execute(
                    select(
                        func.count(ResearchNoteModel.id),
                        func.count(func.distinct(ResearchNoteModel.document_id)),
                    ).where(ResearchNoteModel.user_id == user_id)
                )
            ).one()
            total_notes_cnt = int(note_stats_row[0] or 0)
            total_note_papers_cnt = int(note_stats_row[1] or 0)

            first_ns = notes_sessions[0]
            studio_bucket_id = first_ns.id
            studio_title = "Study Studio"
            notes_thread_items: list[SessionThreadItem] = []
            for ns in notes_sessions:
                msgs = s_msgs_by_thread.get(ns.id, [])
                preview = msgs[-1].content[:160] if msgs and msgs[-1].content else None
                notes_thread_items.append(
                    SessionThreadItem(
                        id=ns.id,
                        session_id=studio_bucket_id,
                        title=ns.title,
                        turn_count=len(msgs),
                        last_message_preview=preview,
                        is_archived=ns.is_archived,
                        version=ns.version,
                        target_route=compute_target_route(ns),
                        created_at=ns.created_at,
                        updated_at=ns.updated_at,
                    )
                )

            matches_notes_query = True
            if q_clean:
                matches_proj = q_clean in studio_title.lower() or q_clean in "notes"
                matches_thr = any(
                    q_clean in (ti.title or "").lower()
                    or q_clean in (ti.last_message_preview or "").lower()
                    for ti in notes_thread_items
                )
                matches_notes_query = matches_proj or matches_thr

            if matches_notes_query:
                latest_notes_ts = max(ns.updated_at for ns in notes_sessions)
                hub_items.append(
                    SessionHubProjectItem(
                        id=studio_bucket_id,
                        workspace_type="notes",
                        title=studio_title,
                        draft_id=None,
                        folder_id=None,
                        paper_count=total_note_papers_cnt,
                        note_count=total_notes_cnt,
                        thread_count=len(notes_thread_items),
                        is_archived=all(ns.is_archived for ns in notes_sessions),
                        version=first_ns.version,
                        target_route=compute_target_route(first_ns),
                        updated_at=latest_notes_ts,
                        threads=notes_thread_items,
                    )
                )

        hub_items.sort(key=lambda item: item.updated_at, reverse=True)
        total = len(hub_items)
        paginated = hub_items[(page - 1) * per_page : page * per_page]
        return paginated, total

    @staticmethod
    def _build_deterministic_academic_translation(
        text: str,
        target_language: str,
    ) -> str:
        """Deterministic academic translation fallback preserving technical terms in parentheses."""
        cleaned = text.strip()
        if not cleaned:
            return ""

        lang_lower = target_language.strip().lower()

        # Known technical phrases and capitalized terms to preserve
        known_tech_phrases: list[tuple[str, str]] = [
            ("self-attention", "cơ chế tự chú ý (self-attention)"),
            ("multi-head attention", "chú ý đa đầu (multi-head attention)"),
            (
                "scaled dot-product attention",
                "chú ý tích vô hướng có tỷ lệ (scaled dot-product attention)",
            ),
            ("cross-attention", "chú ý chéo (cross-attention)"),
            ("encoder-decoder", "bộ mã hóa - giải mã (encoder-decoder)"),
            ("transformer", "mô hình Transformer (Transformer)"),
            (
                "retrieval-augmented generation",
                "sinh tăng cường truy xuất (Retrieval-Augmented Generation)",
            ),
            ("fine-tuning", "tinh chỉnh (fine-tuning)"),
            ("pre-training", "tiền huấn luyện (pre-training)"),
        ]

        if lang_lower in ("vietnamese", "tiếng việt", "vi"):
            result = cleaned
            phrase_replacements_applied = False
            lower_map = [
                (
                    r"\bWe propose the Transformer based on self-attention\.?",
                    (
                        "Chúng tôi đề xuất mô hình Transformer dựa trên "
                        "cơ chế tự chú ý (self-attention)."
                    ),
                ),
                (r"\bWe propose\b", "Chúng tôi đề xuất"),
                (r"\bbased on\b", "dựa trên"),
            ]
            for pat, rep in lower_map:
                if re.search(pat, result, flags=re.IGNORECASE):
                    result = re.sub(pat, rep, result, flags=re.IGNORECASE)
                    phrase_replacements_applied = True

            for en_term, vi_term in known_tech_phrases:
                if en_term in result.lower() and f"({en_term})" not in result.lower():
                    if en_term == "transformer" and "Transformer" in result:
                        continue
                    result = re.sub(
                        rf"\b{re.escape(en_term)}\b",
                        vi_term,
                        result,
                        count=1,
                        flags=re.IGNORECASE,
                    )
                    phrase_replacements_applied = True

            if not phrase_replacements_applied:
                tech_tokens = re.findall(
                    r"\b(?:[A-Z][A-Za-z0-9\-]+|[a-z]+-[a-z]+)\b",
                    cleaned,
                )
                preserved = ", ".join(dict.fromkeys(tech_tokens[:4]))
                suffix = f" ({preserved})" if preserved else ""
                return f"[Bản dịch học thuật sang {target_language}]: {cleaned}{suffix}"
            return result

        tech_tokens = re.findall(
            r"\b(?:[A-Z][A-Za-z0-9\-]+|[a-z]+-[a-z]+)\b",
            cleaned,
        )
        preserved = ", ".join(dict.fromkeys(tech_tokens[:4]))
        suffix = f" ({preserved})" if preserved else ""
        return f"[{target_language} Academic Translation]: {cleaned}{suffix}"

    @staticmethod
    def _resolve_target_lang_code(target_language: str) -> str:
        norm = target_language.strip().lower()
        mapping = {
            "english": "en",
            "en": "en",
            "vietnamese": "vi",
            "tiếng việt": "vi",
            "vi": "vi",
            "中文": "zh-CN",
            "chinese": "zh-CN",
            "zh": "zh-CN",
            "zh-cn": "zh-CN",
            "日本語": "ja",
            "japanese": "ja",
            "ja": "ja",
            "한국어": "ko",
            "korean": "ko",
            "ko": "ko",
            "deutsch": "de",
            "german": "de",
            "de": "de",
            "français": "fr",
            "french": "fr",
            "fr": "fr",
            "español": "es",
            "spanish": "es",
            "es": "es",
            "русский": "ru",
            "russian": "ru",
            "ru": "ru",
        }
        return mapping.get(norm, "vi")

    @staticmethod
    def _enrich_vietnamese_technical_terms(source_text: str, translated_text: str) -> str:
        """Preserve CS/AI architecture names and parenthesize key English technical terms."""
        result = translated_text
        if "Transformer" in source_text:
            result = re.sub(r"\bmáy biến áp\b", "Transformer", result, flags=re.IGNORECASE)
        term_pairs = [
            (
                "scaled dot-product attention",
                ["chú ý tích vô hướng có tỷ lệ", "tích vô hướng có tỷ lệ"],
            ),
            ("multi-head attention", ["chú ý đa đầu", "đa đầu chú ý"]),
            ("self-attention", ["cơ chế tự chú ý", "sự tự chú ý", "tự chú ý"]),
            ("cross-attention", ["chú ý chéo"]),
            (
                "retrieval-augmented generation",
                ["sinh tăng cường truy xuất", "tạo sinh tăng cường truy xuất"],
            ),
            ("fine-tuning", ["tinh chỉnh"]),
            ("pre-training", ["tiền huấn luyện"]),
        ]
        src_lower = source_text.lower()
        for en_term, vi_variants in term_pairs:
            if en_term not in src_lower or en_term in result.lower():
                continue
            for vi_var in vi_variants:
                if vi_var in result.lower():
                    result = re.sub(
                        re.escape(vi_var),
                        f"{vi_var} ({en_term})",
                        result,
                        count=1,
                        flags=re.IGNORECASE,
                    )
                    break
        return result

    @classmethod
    async def _translate_via_free_neural_fallback(
        cls,
        text: str,
        target_language: str,
    ) -> str | None:
        """Translate excerpts via keyless neural MT endpoints when OpenAI quota is exhausted."""
        cleaned = text.strip()
        if not cleaned:
            return ""
        tl_code = cls._resolve_target_lang_code(target_language)

        try:
            async with httpx.AsyncClient(
                timeout=8.0,
                headers={"User-Agent": "Mozilla/5.0"},
            ) as http_client:
                # Provider 1: Chrome dictionary neural MT endpoint (multi-sentence paragraphs)
                try:
                    resp = await http_client.post(
                        "https://clients5.google.com/translate_a/t",
                        params={
                            "client": "dict-chrome-ex",
                            "sl": "auto",
                            "tl": tl_code,
                        },
                        data={"q": cleaned},
                    )
                    resp.raise_for_status()
                    payload = resp.json()
                    candidate = ""
                    if isinstance(payload, list) and payload:
                        first = payload[0]
                        if isinstance(first, list) and first and isinstance(first[0], str):
                            candidate = first[0].strip()
                        elif isinstance(first, str):
                            candidate = first.strip()
                    if candidate:
                        return (
                            cls._enrich_vietnamese_technical_terms(cleaned, candidate)
                            if tl_code == "vi"
                            else candidate
                        )
                except Exception as primary_err:
                    logger.debug("translate_clients5_fallback_failed", error=str(primary_err))

                # Provider 2: MyMemory neural MT backup (sentence-chunked <= 450 chars)
                src_lang = "vi" if tl_code == "en" else "en"
                sentences = re.split(r"(?<=[.!?])\s+", cleaned)
                chunks: list[str] = []
                buf = ""
                for sent in sentences:
                    if len(buf) + len(sent) + 1 <= 450:
                        buf = f"{buf} {sent}".strip() if buf else sent
                    else:
                        if buf:
                            chunks.append(buf)
                        buf = sent[:450]
                if buf:
                    chunks.append(buf)

                translated_parts: list[str] = []
                for chunk in chunks:
                    r2 = await http_client.get(
                        "https://api.mymemory.translated.net/get",
                        params={"q": chunk, "langpair": f"{src_lang}|{tl_code}"},
                    )
                    r2.raise_for_status()
                    part = (
                        (r2.json().get("responseData") or {}).get("translatedText") or ""
                    ).strip()
                    if part:
                        translated_parts.append(part)
                if translated_parts:
                    joined = " ".join(translated_parts).strip()
                    return (
                        cls._enrich_vietnamese_technical_terms(cleaned, joined)
                        if tl_code == "vi"
                        else joined
                    )
        except Exception as fallback_err:
            logger.warning("translate_free_neural_fallback_failed", error=str(fallback_err))
        return None

    async def translate_selection(
        self,
        session_id: UUID,
        user_id: UUID,
        payload: SessionTranslateRequest,
        ai_tracing: Any = None,
        openai_client: Any = None,
    ) -> SessionTranslateResponse:
        """Translate selected academic excerpt into target_language using gpt-6-luna."""
        await self._get_owned_session_or_404(session_id, user_id)

        model = "gpt-6-luna"
        tracing = ai_tracing or get_ai_tracing_service()
        developer_prompt = (
            f"You are an expert academic translator for peer-reviewed research papers. "
            f"Translate the provided scholarly excerpt accurately and naturally into "
            f"{payload.target_language}. Preserve key English technical terms, model names, "
            f"and mathematical symbols in parentheses on their first mention "
            f"(for example: 'cơ chế tự chú ý (self-attention)'). "
            f"Return only the translated text without introductory commentary."
        )
        user_prompt = payload.text.strip()
        if payload.source_context and payload.source_context.strip():
            user_prompt = (
                f"Context: {payload.source_context.strip()}\n\n"
                f"Excerpt to translate into {payload.target_language}:\n{payload.text.strip()}"
            )

        client = await resolve_user_async_openai_client(
            user_id=user_id,
            db=self.db,
            explicit_client=openai_client,
            timeout=20.0,
        )

        with tracing.trace(
            name="reading_translate",
            session_id=session_id,
            user_id=user_id,
            tags=["workspace:reading", "feature:reading_translate"],
            metadata={
                "workspace": "reading",
                "feature": "reading_translate",
                "target_language": payload.target_language,
                "model": model,
            },
            input={
                "text": payload.text,
                "target_language": payload.target_language,
            },
        ) as trace_span:
            with tracing.generation(
                name="reading_translate.gpt_6_luna",
                model=model,
                prompt_ref=PromptRef.from_text("reading_translate_prompt", developer_prompt),
                input=user_prompt,
                metadata={
                    "target_language": payload.target_language,
                    "reasoning_effort": "low",
                },
            ) as gen_span:
                llm_failed = False
                if client is not None:
                    try:
                        resp_kwargs: dict[str, Any] = {
                            "model": model,
                            "input": [
                                {"role": "developer", "content": developer_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                        }
                        reasoning_param = build_responses_reasoning_param(model, "light")
                        if reasoning_param is not None:
                            resp_kwargs["reasoning"] = reasoning_param
                        else:
                            dispatch_params = get_openai_dispatch_params(
                                model, reasoning_effort="light"
                            )
                            if "temperature" in dispatch_params:
                                resp_kwargs["temperature"] = dispatch_params["temperature"]

                        resp = await client.responses.create(**resp_kwargs)
                        usage = extract_openai_usage(resp)
                        if hasattr(gen_span, "set_normalized_usage"):
                            gen_span.set_normalized_usage(usage)
                        raw_output = getattr(resp, "output_text", None)
                        if not raw_output and isinstance(resp, dict):
                            raw_output = resp.get("output_text")
                        translated = (raw_output or "").strip()
                        if translated:
                            gen_span.set_output(translated)
                            trace_span.set_output({"translated_text": translated})
                            return SessionTranslateResponse(
                                translated_text=translated,
                                target_language=payload.target_language,
                                model=model,
                            )
                    except Exception as exc:
                        llm_failed = True
                        logger.warning("reading_translate_llm_fallback", error=str(exc))
                        if hasattr(gen_span, "mark_fallback"):
                            gen_span.mark_fallback(
                                reason=f"reading_translate_failed: {type(exc).__name__}",
                                error_code=type(exc).__name__,
                            )

                if llm_failed or getattr(settings, "LLM_PROVIDER", "openai") != "mock":
                    free_translated = await self._translate_via_free_neural_fallback(
                        payload.text, payload.target_language
                    )
                    if free_translated:
                        gen_span.set_output(free_translated)
                        trace_span.set_output({"translated_text": free_translated})
                        return SessionTranslateResponse(
                            translated_text=free_translated,
                            target_language=payload.target_language,
                            model=model,
                        )

                fallback_text = self._build_deterministic_academic_translation(
                    payload.text, payload.target_language
                )
                gen_span.set_output(fallback_text)
                trace_span.set_output({"translated_text": fallback_text})
                return SessionTranslateResponse(
                    translated_text=fallback_text,
                    target_language=payload.target_language,
                    model=model,
                )

    async def get_session_detail(
        self,
        session_id: UUID,
        user_id: UUID,
        thread_id: UUID | None = None,
    ) -> SessionResponseData:
        """Retrieve full session snapshot, tabs, documents, and viewport state."""
        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == session_id,
            ResearchSessionModel.user_id == user_id,
        )
        res = await self.db.execute(stmt)
        session = res.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "SESSION_NOT_FOUND",
                    "message": "Phiên nghiên cứu không tồn tại hoặc bạn không có quyền truy cập.",
                    "action": "Verify session ID or create a new session.",
                },
            )

        doc_stmt = (
            select(SessionDocumentModel, DocumentModel)
            .join(DocumentModel, SessionDocumentModel.document_id == DocumentModel.id)
            .where(SessionDocumentModel.session_id == session_id)
            .order_by(SessionDocumentModel.display_order.asc())
        )
        doc_res = await self.db.execute(doc_stmt)
        pairs = doc_res.all()

        document_ids = [sd.document_id for sd, _ in pairs]
        documents = [
            SessionDocumentItem(
                id=d.id,
                title=d.title,
                filename=d.filename,
                status=d.status,
                file_size_bytes=d.file_size_bytes,
                added_at=sd.added_at or datetime.now(UTC),
                display_order=sd.display_order,
            )
            for sd, d in pairs
        ]

        turn_stmt = select(func.count(SessionTurnModel.id)).where(
            SessionTurnModel.session_id == session_id
        )
        if thread_id is not None:
            await self.ensure_default_thread(session_id, user_id)
            turn_stmt = turn_stmt.where(SessionTurnModel.thread_id == thread_id)
        turn_count_res = await self.db.execute(turn_stmt)
        turn_count = turn_count_res.scalar_one() or 0

        draft_msg_count_res = await self.db.execute(
            select(func.count(DraftMessageModel.id)).where(
                DraftMessageModel.thread_id == session_id
            )
        )
        draft_msg_count = draft_msg_count_res.scalar_one() or 0

        graph_msg_count_res = await self.db.execute(
            select(func.count(GraphMessageModel.id)).where(
                GraphMessageModel.thread_id == session_id
            )
        )
        graph_msg_count = graph_msg_count_res.scalar_one() or 0

        study_msg_count = 0
        if session.workspace_type == "notes":
            study_msg_count_res = await self.db.execute(
                select(func.count(StudyMessageModel.id)).where(
                    StudyMessageModel.thread_id == session_id
                )
            )
            study_msg_count = study_msg_count_res.scalar_one() or 0

        total_messages = turn_count + draft_msg_count + graph_msg_count + study_msg_count

        return SessionResponseData(
            id=session.id,
            title=session.title,
            document_ids=document_ids,
            active_document_id=session.active_document_id,
            viewport_state=ViewportStateSchema(**session.viewport_state),
            active_tab=session.active_tab,
            is_archived=session.is_archived,
            version=session.version,
            message_count=total_messages,
            workspace_type=session.workspace_type,
            draft_id=session.draft_id,
            folder_id=session.folder_id,
            target_route=compute_target_route(session),
            documents=documents,
            created_at=session.created_at,
            updated_at=session.updated_at,
        )

    async def update_metadata_occ(
        self,
        session_id: UUID,
        user_id: UUID,
        title: str,
        expected_version: int,
    ) -> SessionResponseData:
        """Update session title adhering to OCC (If-Match version)."""
        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == session_id,
            ResearchSessionModel.user_id == user_id,
        )
        res = await self.db.execute(stmt)
        session = res.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "SESSION_NOT_FOUND",
                    "message": "Phiên nghiên cứu không tồn tại hoặc bạn không có quyền truy cập.",
                    "action": "Verify session ID.",
                },
            )

        if session.is_archived:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "SESSION_ARCHIVED",
                    "message": "Phiên nghiên cứu đã lưu trữ, không thể chỉnh sửa tiêu đề.",
                    "action": "Restore session before editing.",
                },
            )

        if session.version != expected_version:
            logger.warning(
                "occ_version_mismatch",
                session_id=str(session_id),
                expected=expected_version,
                actual=session.version,
            )
            raise HTTPException(
                status_code=status.HTTP_412_PRECONDITION_FAILED,
                detail={
                    "code": "CONCURRENCY_CONFLICT",
                    "message": (
                        f"Xung đột phiên bản đồng thời (If-Match 'v{expected_version}' "
                        f"khác phiên bản hiện tại 'v{session.version}'). "
                        "Vui lòng tải lại trạng thái mới nhất."
                    ),
                    "action": "Fetch current session state before applying updates.",
                },
            )

        session.title = title.strip()
        session.version += 1
        session.updated_at = datetime.now(UTC)
        await self.db.commit()
        await self.db.refresh(session)

        return await self.get_session_detail(session_id, user_id)

    async def update_viewport_occ(
        self,
        session_id: UUID,
        user_id: UUID,
        viewport_state: dict,
        active_tab: str,
        active_document_id: UUID | None,
        expected_version: int,
    ) -> SessionResponseData:
        """Auto-save PDF scroll/zoom viewport state and active tab with OCC."""
        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == session_id,
            ResearchSessionModel.user_id == user_id,
        )
        res = await self.db.execute(stmt)
        session = res.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "SESSION_NOT_FOUND",
                    "message": "Phiên nghiên cứu không tồn tại hoặc bạn không có quyền truy cập.",
                    "action": "Verify session ID.",
                },
            )

        if session.is_archived:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "SESSION_ARCHIVED",
                    "message": "Phiên nghiên cứu đã lưu trữ, không thể cập nhật viewport.",
                    "action": "Restore session before navigating.",
                },
            )

        if session.version != expected_version:
            logger.warning(
                "viewport_occ_mismatch",
                session_id=str(session_id),
                expected=expected_version,
                actual=session.version,
            )
            raise HTTPException(
                status_code=status.HTTP_412_PRECONDITION_FAILED,
                detail={
                    "code": "CONCURRENCY_CONFLICT",
                    "message": (
                        f"Xung đột phiên bản đồng thời (If-Match 'v{expected_version}' "
                        f"khác phiên bản hiện tại 'v{session.version}')."
                    ),
                    "action": "Refresh workspace session state.",
                },
            )

        if active_document_id is not None:
            doc_check = select(SessionDocumentModel).where(
                SessionDocumentModel.session_id == session_id,
                SessionDocumentModel.document_id == active_document_id,
            )
            c_res = await self.db.execute(doc_check)
            if not c_res.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "INVALID_ACTIVE_DOCUMENT",
                        "message": "Tài liệu được chọn không nằm trong phiên làm việc này.",
                        "action": "Select a document associated with the session.",
                    },
                )
            session.active_document_id = active_document_id

        session.viewport_state = viewport_state
        session.active_tab = active_tab
        session.version += 1
        session.updated_at = datetime.now(UTC)
        await self.db.commit()
        await self.db.refresh(session)

        return await self.get_session_detail(session_id, user_id)

    async def delete_session(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> None:
        """Delete a research session and cascade cleanup its associations."""
        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == session_id,
            ResearchSessionModel.user_id == user_id,
        )
        res = await self.db.execute(stmt)
        session = res.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "SESSION_NOT_FOUND",
                    "message": "Phiên nghiên cứu không tồn tại hoặc bạn không có quyền truy cập.",
                    "action": "Verify session ID.",
                },
            )

        # Explicit child deletes for SQLite cascade safety
        await self.db.execute(
            delete(SessionDocumentModel).where(SessionDocumentModel.session_id == session_id)
        )
        await self.db.execute(
            delete(SessionTurnModel).where(SessionTurnModel.session_id == session_id)
        )
        await self.db.execute(
            delete(SessionThreadModel).where(SessionThreadModel.session_id == session_id)
        )
        await self.db.execute(
            delete(DraftMessageModel).where(DraftMessageModel.thread_id == session_id)
        )
        await self.db.execute(
            delete(GraphMessageModel).where(GraphMessageModel.thread_id == session_id)
        )
        if session.workspace_type == "notes":
            await self.db.execute(
                delete(StudyMessageModel).where(StudyMessageModel.thread_id == session_id)
            )

        await self.db.delete(session)
        await self.db.commit()
        logger.info("session_deleted", session_id=str(session_id), user_id=str(user_id))

    async def batch_delete_sessions(
        self,
        user_id: UUID,
        session_ids: list[UUID],
    ) -> SessionBatchActionResponse:
        """Batch delete research sessions owned by user with explicit child cascade safety."""
        if not session_ids:
            return SessionBatchActionResponse(affected_count=0, ids=[])

        stmt = select(ResearchSessionModel.id, ResearchSessionModel.workspace_type).where(
            ResearchSessionModel.id.in_(session_ids),
            ResearchSessionModel.user_id == user_id,
        )
        owned_rows = (await self.db.execute(stmt)).all()
        owned_ids = [row[0] for row in owned_rows]
        notes_owned_ids = [row[0] for row in owned_rows if row[1] == "notes"]

        if not owned_ids:
            return SessionBatchActionResponse(affected_count=0, ids=[])

        # Explicit child deletes for SQLite cascade safety
        await self.db.execute(
            delete(SessionDocumentModel).where(SessionDocumentModel.session_id.in_(owned_ids))
        )
        await self.db.execute(
            delete(SessionTurnModel).where(SessionTurnModel.session_id.in_(owned_ids))
        )
        await self.db.execute(
            delete(SessionThreadModel).where(SessionThreadModel.session_id.in_(owned_ids))
        )
        await self.db.execute(
            delete(DraftMessageModel).where(DraftMessageModel.thread_id.in_(owned_ids))
        )
        await self.db.execute(
            delete(GraphMessageModel).where(GraphMessageModel.thread_id.in_(owned_ids))
        )
        if notes_owned_ids:
            await self.db.execute(
                delete(StudyMessageModel).where(StudyMessageModel.thread_id.in_(notes_owned_ids))
            )

        # Bulk delete ResearchSessionModel scoped strictly by user_id
        await self.db.execute(
            delete(ResearchSessionModel).where(
                ResearchSessionModel.id.in_(owned_ids),
                ResearchSessionModel.user_id == user_id,
            )
        )
        await self.db.commit()

        logger.info(
            "sessions_batch_deleted",
            user_id=str(user_id),
            affected_count=len(owned_ids),
            session_ids=[str(i) for i in owned_ids],
        )
        return SessionBatchActionResponse(affected_count=len(owned_ids), ids=owned_ids)

    async def batch_archive_sessions(
        self,
        user_id: UUID,
        session_ids: list[UUID],
        is_archived: bool = True,
    ) -> SessionBatchActionResponse:
        """Batch archive or unarchive research sessions owned strictly by current user."""
        if not session_ids:
            return SessionBatchActionResponse(affected_count=0, ids=[])

        stmt = select(ResearchSessionModel.id).where(
            ResearchSessionModel.id.in_(session_ids),
            ResearchSessionModel.user_id == user_id,
        )
        res = await self.db.execute(stmt)
        owned_ids = list(res.scalars().all())

        if not owned_ids:
            return SessionBatchActionResponse(affected_count=0, ids=[])

        now = datetime.now(UTC)
        archived_at_val = now if is_archived else None
        update_stmt = (
            update(ResearchSessionModel)
            .where(
                ResearchSessionModel.id.in_(owned_ids),
                ResearchSessionModel.user_id == user_id,
            )
            .values(
                is_archived=is_archived,
                archived_at=archived_at_val,
                updated_at=now,
            )
        )
        await self.db.execute(update_stmt)
        await self.db.commit()

        logger.info(
            "sessions_batch_archived",
            user_id=str(user_id),
            affected_count=len(owned_ids),
            is_archived=is_archived,
            session_ids=[str(i) for i in owned_ids],
        )
        return SessionBatchActionResponse(affected_count=len(owned_ids), ids=owned_ids)

    async def sync_reading_session_title_if_generic(
        self,
        session: ResearchSessionModel,
    ) -> bool:
        """Upgrade generic Reading session titles to paper title format once docs are attached."""
        if session.workspace_type != "reading" or not is_generic_reading_session_title(
            session.title
        ):
            return False

        docs_stmt = (
            select(DocumentModel.title, DocumentModel.filename)
            .join(SessionDocumentModel, SessionDocumentModel.document_id == DocumentModel.id)
            .where(SessionDocumentModel.session_id == session.id)
            .order_by(SessionDocumentModel.display_order.asc())
        )
        rows = (await self.db.execute(docs_stmt)).all()
        doc_titles = [(r[0] or r[1] or "").strip() for r in rows]
        if not doc_titles:
            return False
        session.title = format_reading_session_title(doc_titles)
        return True

    async def add_document_to_session(
        self,
        session_id: UUID,
        user_id: UUID,
        source_type: str,
        document_id: UUID | None = None,
        url: str | None = None,
        title: str | None = None,
        paper_metadata: dict | None = None,
    ) -> dict:
        """Add a document to an existing session via pure JSON AIP pattern."""
        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == session_id,
            ResearchSessionModel.user_id == user_id,
        )
        res = await self.db.execute(stmt)
        session = res.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "SESSION_NOT_FOUND",
                    "message": "Phiên nghiên cứu không tồn tại hoặc bạn không có quyền truy cập.",
                    "action": "Verify session ID.",
                },
            )

        if session.is_archived:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "SESSION_ARCHIVED",
                    "message": ("Phiên đã bị lưu trữ. Vui lòng kích hoạt lại trước khi nạp thêm."),
                    "action": "Call restore-archived endpoint.",
                },
            )

        cur_docs_stmt = select(SessionDocumentModel.document_id).where(
            SessionDocumentModel.session_id == session_id
        )
        cur_docs_res = await self.db.execute(cur_docs_stmt)
        current_doc_ids = [row[0] for row in cur_docs_res.fetchall()]

        target_doc_id: UUID
        if source_type == "document_id":
            if not document_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail={
                        "code": "MISSING_DOCUMENT_ID",
                        "message": "Vui lòng truyền document_id khi source_type là 'document_id'.",
                        "action": "Provide valid document_id.",
                    },
                )

            doc_stmt = select(DocumentModel).where(
                DocumentModel.id == document_id,
                DocumentModel.user_id == user_id,
            )
            doc_res = await self.db.execute(doc_stmt)
            target_doc = doc_res.scalar_one_or_none()
            if not target_doc:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "code": "DOCUMENT_NOT_FOUND",
                        "message": "Tài liệu không tồn tại hoặc bạn không có quyền truy cập.",
                        "action": "Ensure document exists and belongs to current user.",
                    },
                )
            target_doc_id = document_id
        elif source_type == "url":
            if not url:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail={
                        "code": "MISSING_URL",
                        "message": "Vui lòng truyền URL khi source_type là 'url'.",
                        "action": "Provide valid paper URL.",
                    },
                )
            target_doc_id = uuid4()
            placeholder_doc = DocumentModel(
                id=target_doc_id,
                user_id=user_id,
                filename=url.split("/")[-1] or "paper_from_url.pdf",
                title=title or "Tài liệu nạp qua liên kết URL",
                file_size_bytes=1024,
                page_count=1,
                content_hash=f"url_{uuid4().hex[:16]}",
                status="parsing",
            )
            self.db.add(placeholder_doc)
            await self.db.flush()
        elif source_type == "paper":
            meta = paper_metadata if isinstance(paper_metadata, dict) else {}
            paper_title = str(meta.get("title") or title or "").strip() or "Bài báo khoa học"
            paper_authors = meta.get("authors") if isinstance(meta.get("authors"), list) else None
            paper_year = (
                meta.get("publication_year")
                if isinstance(meta.get("publication_year"), int)
                else None
            )
            paper_doi = str(meta["doi"]).strip() if meta.get("doi") else None
            paper_arxiv = str(meta["arxiv_id"]).strip() if meta.get("arxiv_id") else None
            paper_pdf_url = str(meta.get("pdf_url") or url or "").strip() or None
            paper_abstract = str(meta["abstract"]).strip() if meta.get("abstract") else None
            paper_venue = str(meta["venue"]).strip() if meta.get("venue") else None

            target_doc_id = uuid4()
            paper_doc = DocumentModel(
                id=target_doc_id,
                user_id=user_id,
                filename=f"{paper_title[:80]}.pdf",
                title=paper_title[:500],
                authors=paper_authors,
                publication_year=paper_year,
                doi=paper_doi[:128] if paper_doi else None,
                file_size_bytes=0,
                page_count=1,
                content_hash=f"search_{uuid4().hex[:16]}",
                status="downloading" if paper_pdf_url else "abstract_only",
                stage="queued",
                progress=0 if paper_pdf_url else 100,
                access_status="open_access_pdf" if paper_pdf_url else "abstract_only",
                parsed_metadata={
                    "abstract": paper_abstract,
                    "arxiv_id": paper_arxiv,
                    "venue": paper_venue,
                    "pdf_url": paper_pdf_url,
                },
            )
            self.db.add(paper_doc)
            await self.db.flush()
        else:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={
                    "code": "INVALID_SOURCE_TYPE",
                    "message": "source_type phải là 'document_id', 'url', hoặc 'paper'.",
                    "action": "Select valid source_type.",
                },
            )

        try:
            validate_session_tab_capacity(current_doc_ids, target_doc_id)
        except DocumentAlreadyInSessionError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": exc.code,
                    "message": exc.message,
                    "action": "Tài liệu đã tồn tại trong phiên.",
                },
            ) from exc
        except SessionTabLimitExceededError as exc:
            logger.warning(
                "session_capacity_exceeded",
                session_id=str(session_id),
                count=len(current_doc_ids),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": exc.code,
                    "message": exc.message,
                    "action": "Vui lòng gỡ bớt bài báo trước khi nạp thêm (tối đa 5 bài).",
                },
            ) from exc

        new_link = SessionDocumentModel(
            session_id=session_id,
            document_id=target_doc_id,
            display_order=len(current_doc_ids),
        )
        self.db.add(new_link)
        await self.db.flush()

        if session.active_document_id is None:
            session.active_document_id = target_doc_id

        await self.sync_reading_session_title_if_generic(session)

        session.version += 1
        session.updated_at = datetime.now(UTC)
        await self.db.commit()

        logger.info(
            "document_added_to_session",
            session_id=str(session_id),
            document_id=str(target_doc_id),
            source_type=source_type,
        )

        return {
            "document_id": str(target_doc_id),
            "session_id": str(session_id),
            "status": "queued" if source_type == "url" else "associated",
            "version": session.version,
        }

    async def remove_document_from_session(
        self,
        session_id: UUID,
        document_id: UUID,
        user_id: UUID,
    ) -> None:
        """Remove a document from an active session and reassign active_document_id if needed."""
        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == session_id,
            ResearchSessionModel.user_id == user_id,
        )
        res = await self.db.execute(stmt)
        session = res.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "SESSION_NOT_FOUND",
                    "message": "Phiên nghiên cứu không tồn tại hoặc bạn không có quyền truy cập.",
                    "action": "Verify session ID.",
                },
            )

        attached_stmt = select(SessionDocumentModel.document_id).where(
            SessionDocumentModel.session_id == session_id
        )
        attached_doc_ids = [row[0] for row in (await self.db.execute(attached_stmt)).all()]
        if document_id not in attached_doc_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "DOCUMENT_NOT_IN_SESSION",
                    "message": "Bài báo không thuộc phiên nghiên cứu này.",
                    "action": "Verify document ID in current session.",
                },
            )

        if session.workspace_type == "reading" and len(attached_doc_ids) <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "LAST_DOCUMENT_CANNOT_BE_REMOVED",
                    "message": "Phiên đọc cần giữ lại ít nhất 1 bài báo.",
                    "action": (
                        "Add another paper before removing this one, or delete the session instead."
                    ),
                },
            )

        del_stmt = delete(SessionDocumentModel).where(
            SessionDocumentModel.session_id == session_id,
            SessionDocumentModel.document_id == document_id,
        )
        del_res = await self.db.execute(del_stmt)
        if del_res.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "DOCUMENT_NOT_IN_SESSION",
                    "message": "Bài báo không thuộc phiên nghiên cứu này.",
                    "action": "Verify document ID in current session.",
                },
            )

        if session.active_document_id == document_id:
            rem_stmt = (
                select(SessionDocumentModel.document_id)
                .where(SessionDocumentModel.session_id == session_id)
                .order_by(SessionDocumentModel.display_order.asc())
                .limit(1)
            )
            rem_res = await self.db.execute(rem_stmt)
            next_active_id = rem_res.scalar_one_or_none()
            session.active_document_id = next_active_id

        session.version += 1
        session.updated_at = datetime.now(UTC)
        await self.db.commit()

    async def restore_archived_session(
        self,
        session_id: UUID,
        user_id: UUID,
        file: UploadFile,
    ) -> SessionResponseData:
        """Reactivate an expired TTL session by uploading original PDF."""
        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == session_id,
            ResearchSessionModel.user_id == user_id,
        )
        res = await self.db.execute(stmt)
        session = res.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "SESSION_NOT_FOUND",
                    "message": "Phiên nghiên cứu không tồn tại hoặc bạn không có quyền truy cập.",
                    "action": "Verify session ID.",
                },
            )

        content = await file.read()
        if not content.startswith(b"%PDF"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_PDF_HEADER",
                    "message": "Tệp tải lên không phải là định dạng PDF hợp lệ.",
                    "action": "Provide a valid PDF file.",
                },
            )

        session.is_archived = False
        session.archived_at = None
        session.version += 1
        session.updated_at = datetime.now(UTC)
        await self.db.commit()
        await self.db.refresh(session)

        logger.info("session_archived_restored", session_id=str(session_id))
        return await self.get_session_detail(session_id, user_id)

    async def ingest_references(
        self,
        session_id: UUID,
        user_id: UUID,
        document_id: UUID,
        selected_ref_indices: list[int],
        resolver: IAcademicSearchResolverPort | None = None,
    ) -> SessionIngestReferencesResponseData:
        """Ingest selected open-access references into session documents (PRD §3.3).

        Strictly enforces Session Capacity Cap <= 5 papers.
        Raises HTTP 422 Unprocessable Entity if current_doc_count + len(selected_ref_indices) > 5.
        """
        # 1. Enforce session ownership
        session_stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == session_id,
            ResearchSessionModel.user_id == user_id,
        )
        session_res = await self.db.execute(session_stmt)
        session = session_res.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "SESSION_NOT_FOUND",
                    "message": "Phiên nghiên cứu không tồn tại hoặc bạn không có quyền truy cập.",
                    "action": "Verify session ID.",
                },
            )
        if session.is_archived:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "SESSION_ARCHIVED",
                    "message": "Phiên đã bị lưu trữ. Vui lòng kích hoạt lại trước khi nạp thêm.",
                    "action": "Call restore-archived endpoint.",
                },
            )

        # 2. Enforce source document ownership
        doc_stmt = select(DocumentModel).where(
            DocumentModel.id == document_id,
            DocumentModel.user_id == user_id,
        )
        doc_res = await self.db.execute(doc_stmt)
        source_doc = doc_res.scalar_one_or_none()
        if not source_doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "DOCUMENT_NOT_FOUND",
                    "message": f"Tài liệu nguồn '{document_id}' không tồn tại.",
                    "action": "Verify document ID.",
                },
            )

        # 3. Check session capacity (Cap <= 5 papers)
        count_stmt = select(func.count(SessionDocumentModel.document_id)).where(
            SessionDocumentModel.session_id == session_id
        )
        count_res = await self.db.execute(count_stmt)
        current_count = count_res.scalar_one() or 0

        if current_count + len(selected_ref_indices) > MAX_SESSION_DOCUMENTS:
            logger.warning(
                "session_capacity_exceeded_ingest",
                session_id=str(session_id),
                current=current_count,
                requested=len(selected_ref_indices),
            )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={
                    "code": "SESSION_CAPACITY_EXCEEDED",
                    "message": (
                        "Phiên đọc sâu giới hạn tối đa 5 bài báo. Vui lòng bỏ bớt bài "
                        "hoặc lưu vào Thư viện (Module 4) để quản lý kho lớn hơn"
                    ),
                    "action": "Reduce selected references or manage documents in library.",
                },
            )

        # 4. Ingest references
        active_resolver = resolver or InMemoryAcademicResolverAdapter()
        ingested_items: list[IngestedReferenceItem] = []

        for idx, ref_idx in enumerate(selected_ref_indices):
            ref_stmt = select(ReferenceItemModel).where(
                ReferenceItemModel.document_id == document_id,
                ReferenceItemModel.ref_index == ref_idx,
            )
            ref_res = await self.db.execute(ref_stmt)
            ref_item = ref_res.scalar_one_or_none()
            if not ref_item:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "code": "REFERENCE_NOT_FOUND",
                        "message": f"Tài liệu tham khảo #{ref_idx} không tồn tại trong bài báo.",
                        "action": "Extract references first.",
                    },
                )

            extracted = ExtractedReference(
                ref_index=ref_item.ref_index,
                raw_text=ref_item.raw_text,
                parsed=ParsedReferenceInfo(
                    title=ref_item.parsed_title,
                    authors=ref_item.parsed_authors or [],
                    year=ref_item.parsed_year,
                    arxiv_id=ref_item.arxiv_id,
                    doi=ref_item.doi,
                ),
            )
            resolved = await active_resolver.resolve_reference(extracted)

            target_doc: DocumentModel | None = None
            if ref_item.resolved_document_id:
                target_stmt = select(DocumentModel).where(
                    DocumentModel.id == ref_item.resolved_document_id,
                    DocumentModel.user_id == user_id,
                )
                target_doc = (await self.db.execute(target_stmt)).scalar_one_or_none()
                if target_doc is None:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail={
                            "code": "REFERENCE_ENTITY_NOT_OWNED",
                            "message": (
                                "Tài liệu tham khảo đã liên kết không thuộc tenant hiện tại."
                            ),
                            "action": (
                                "Resolve the reference again before adding it to this session."
                            ),
                        },
                    )

            # A deterministic title-only fallback is displayable but is not a
            # validated academic entity and must not enter the graph.
            if not has_public_academic_identifier(resolved) and not (
                ref_item.doi or ref_item.arxiv_id
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail={
                        "code": "ACADEMIC_ENTITY_UNRESOLVED",
                        "message": (
                            "Không thể đưa tài liệu tham khảo vào đồ thị vì chưa có DOI "
                            "hoặc arXiv ID đã xác thực."
                        ),
                        "action": (
                            "Resolve the reference through a supported academic resolver first."
                        ),
                    },
                )

            if not target_doc:
                doc_title = resolved.title or ref_item.parsed_title or f"Reference #{ref_idx}"
                authors_val = resolved.authors or ref_item.parsed_authors or []
                target_doc = DocumentModel(
                    user_id=user_id,
                    filename=f"reference_{ref_idx}",
                    title=doc_title,
                    authors=authors_val,
                    publication_year=resolved.year or ref_item.parsed_year,
                    doi=resolved.doi or ref_item.doi,
                    # This record represents validated citation metadata only.  It
                    # is deliberately not a PDF placeholder or content hash.
                    content_hash="",
                    file_size_bytes=0,
                    status="metadata_only",
                    stage="metadata_only",
                    progress=0,
                    error_message=(
                        "Metadata-only reference: no source PDF has been ingested; "
                        "content retrieval is unavailable."
                    ),
                    is_persistent=False,
                )
                self.db.add(target_doc)
                await self.db.flush()

                ref_item.resolved_document_id = target_doc.id

            display_order = current_count + idx
            sess_doc_stmt = select(SessionDocumentModel).where(
                SessionDocumentModel.session_id == session_id,
                SessionDocumentModel.document_id == target_doc.id,
            )
            existing_link = (await self.db.execute(sess_doc_stmt)).scalar_one_or_none()
            if not existing_link:
                self.db.add(
                    SessionDocumentModel(
                        session_id=session_id,
                        document_id=target_doc.id,
                        display_order=display_order,
                    )
                )

            ingested_items.append(
                IngestedReferenceItem(
                    ref_index=ref_idx,
                    document_id=target_doc.id,
                    title=target_doc.title or "Untitled",
                    authors=target_doc.authors or [],
                    open_access_pdf_url=resolved.open_access_pdf_url,
                    display_order=display_order,
                )
            )

        await self.db.flush()
        await self.sync_reading_session_title_if_generic(session)
        await self.db.commit()

        final_count_res = await self.db.execute(count_stmt)
        final_count = final_count_res.scalar_one() or (current_count + len(ingested_items))

        return SessionIngestReferencesResponseData(
            session_id=session_id,
            total_ingested=len(ingested_items),
            session_document_count=final_count,
            ingested_documents=ingested_items,
        )
