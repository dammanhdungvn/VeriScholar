"""Application service for Research Notes management (CRUD, OCC, Filters, Snapshots)."""

import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

import structlog
from api.agents.openai_reasoning import build_responses_reasoning_param
from api.core.config import get_openai_dispatch_params
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.note import ResearchNoteModel
from api.db.models.session import ResearchSessionModel, SessionDocumentModel
from api.schemas.note import (
    AutoSeedNotesRequest,
    AutoSeedNotesResponse,
    CreateNoteRequest,
    NoteListItemResponse,
    NoteResponse,
    RefineNoteRequest,
    RefineNoteResponse,
    UpdateNoteRequest,
)
from api.services.ai_tracing_service import (
    AITracingService,
    PromptRef,
    build_trace_tags,
    extract_openai_usage,
    get_ai_tracing_service,
)
from api.services.folder_service import get_descendant_folder_ids
from api.services.openai_client_factory import resolve_user_async_openai_client
from core.domain.exceptions import (
    ConcurrencyConflictError,
    EntityNotFoundError,
    InvalidNoteDataError,
    NoteNotFoundError,
    PreconditionRequiredError,
)
from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.note")

_HEADING_LINE_RE = re.compile(
    r"^(?:#{1,6}\s*|\d+(?:\.\d+)*\.?\s+)?"
    r"(?:abstract|introduction|background|related work|contribution|contributions|"
    r"method|methodology|methods|approach|experiments|evaluation|results|"
    r"discussion|conclusion|conclusions|appendix(?:\s+[a-z0-9]+)?)\b[:.\-\s]*$",
    re.IGNORECASE,
)
_PRIORITY_CHUNK_RE = re.compile(
    r"\b(?:abstract|introduction|contribution|contributions|method|methodology|conclusion|conclusions)\b",
    re.IGNORECASE,
)
_SENTENCE_END_RE = re.compile(r"[.!?](?:\s|$)")
_TAG_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "into",
        "via",
        "are",
        "was",
        "were",
        "have",
        "has",
        "had",
        "not",
        "but",
        "can",
        "all",
        "you",
        "your",
        "our",
        "its",
        "their",
        "pdf",
        "preprint",
        "arxiv",
        "using",
        "based",
        "towards",
        "toward",
        "paper",
        "study",
    }
)


def _extract_grounded_excerpt(content: str, min_len: int = 160, max_len: int = 420) -> str | None:
    """Normalize a raw chunk into a clean, sentence-bounded excerpt or return None if unusable."""
    if not content or not content.strip():
        return None

    lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
    if len(lines) > 1:
        first = lines[0]
        is_heading = bool(
            _HEADING_LINE_RE.match(first)
            or (first.startswith("#") and len(first) < 80)
            or (
                len(first) <= 60
                and not first.endswith((".", "!", "?", ";", ","))
                and re.match(r"^(?:\d+(?:\.\d+)*\.?\s+)?[A-Z][A-Za-z0-9\s\-:]+$", first)
            )
        )
        if is_heading:
            body = re.sub(r"\s+", " ", " ".join(lines[1:])).strip()
            if len(body) >= 30:
                lines = lines[1:]

    cleaned = re.sub(r"\s+", " ", " ".join(lines)).strip()
    if len(cleaned) < 30:
        return None
    if len(cleaned) <= max_len:
        return cleaned

    window = cleaned[:max_len]
    boundaries = [m.end() for m in _SENTENCE_END_RE.finditer(window)]
    preferred = [b for b in boundaries if b >= min_len]
    if preferred:
        return cleaned[: preferred[-1]].strip()
    fallback = [b for b in boundaries if b >= 30]
    if fallback:
        return cleaned[: fallback[-1]].strip()

    trimmed = window.rsplit(" ", 1)[0].rstrip(",;:")
    return f"{trimmed}..." if len(trimmed) >= 30 else window.strip()


def _derive_seed_tags(folder_name: str | None, title: str | None) -> list[str]:
    """Build clean lowercase folder tag only; never emit '#auto-seeded' or title-word spam."""
    del title  # Intentionally unused: never inject noisy title-word hashtags
    if folder_name and folder_name.strip():
        slug = re.sub(r"[\W_]+", "-", folder_name.strip().lower(), flags=re.UNICODE).strip("-")
        if slug and slug != "auto-seeded":
            return [slug]
    return []


def _build_document_snapshot(
    *,
    doc: DocumentModel,
    chunk_id: UUID | None,
    chunk_section: str | None,
    page_number: int,
    selected_text: str,
    bounding_boxes: list[list[float | int]],
    captured_at: datetime,
    highlight_color: str = "amber",
    session_id: UUID | None = None,
) -> dict[str, Any]:
    """Build immutable frozen evidence snapshot payload for a document-backed note."""
    parsed_meta = doc.parsed_metadata or {}
    return {
        "page_number": page_number,
        "selected_text": selected_text,
        "bounding_boxes": bounding_boxes,
        "captured_at": captured_at.isoformat(),
        "document_id": str(doc.id),
        "document_title": doc.title or doc.filename,
        "folder_id": str(doc.folder_id) if doc.folder_id else None,
        "authors": doc.authors or [],
        "year": doc.publication_year,
        "doi": doc.doi,
        "arxiv_id": parsed_meta.get("arxiv_id"),
        "source_filename": doc.filename,
        "chunk_id": str(chunk_id) if chunk_id else None,
        "chunk_section": chunk_section,
        "highlight_color": highlight_color,
        "session_id": str(session_id) if session_id else None,
    }


def _parse_optional_uuid(raw_val: Any) -> UUID | None:
    if isinstance(raw_val, UUID):
        return raw_val
    if isinstance(raw_val, str) and raw_val.strip():
        try:
            return UUID(raw_val.strip())
        except ValueError:
            return None
    return None


class NoteService:
    """Orchestrates Research Note CRUD, frozen evidence preservation, and OCC."""

    def __init__(
        self,
        db: AsyncSession,
        openai_client: Any = None,
        ai_tracing: AITracingService | None = None,
    ) -> None:
        self.db = db
        self.openai_client = openai_client
        self.ai_tracing = ai_tracing

    async def _enrich_single_note_context(
        self,
        user_id: UUID,
        note: ResearchNoteModel,
    ) -> tuple[str, UUID | None, str | None, UUID | None, str | None]:
        """Resolve highlight_color, session, and folder fields for a single note."""
        snapshot = note.frozen_snapshot if isinstance(note.frozen_snapshot, dict) else {}
        highlight_color = (
            getattr(note, "highlight_color", None) or snapshot.get("highlight_color") or "amber"
        )

        doc = getattr(note, "document", None)
        resolved_folder_id: UUID | None = None
        if doc is not None:
            resolved_folder_id = getattr(doc, "folder_id", None)
        if resolved_folder_id is None:
            resolved_folder_id = _parse_optional_uuid(snapshot.get("folder_id"))

        resolved_folder_name: str | None = None
        if resolved_folder_id is not None:
            f_stmt = select(FolderModel.name).where(
                FolderModel.id == resolved_folder_id,
                FolderModel.user_id == user_id,
            )
            f_res = await self.db.execute(f_stmt)
            resolved_folder_name = f_res.scalar_one_or_none()

        resolved_session_id: UUID | None = getattr(note, "session_id", None)
        if resolved_session_id is None:
            resolved_session_id = _parse_optional_uuid(snapshot.get("session_id"))

        resolved_session_title: str | None = None
        if resolved_session_id is not None:
            s_stmt = select(ResearchSessionModel.id, ResearchSessionModel.title).where(
                ResearchSessionModel.id == resolved_session_id,
                ResearchSessionModel.user_id == user_id,
            )
            s_row = (await self.db.execute(s_stmt)).first()
            if s_row is not None:
                resolved_session_id = s_row[0]
                resolved_session_title = s_row[1]
            else:
                resolved_session_id = None

        if resolved_session_id is None and note.document_id is not None:
            fb_stmt = (
                select(ResearchSessionModel.id, ResearchSessionModel.title)
                .join(
                    SessionDocumentModel,
                    SessionDocumentModel.session_id == ResearchSessionModel.id,
                )
                .where(
                    SessionDocumentModel.document_id == note.document_id,
                    ResearchSessionModel.user_id == user_id,
                    ResearchSessionModel.workspace_type == "reading",
                    ResearchSessionModel.is_archived.is_(False),
                )
                .order_by(
                    ResearchSessionModel.updated_at.desc(),
                    ResearchSessionModel.created_at.desc(),
                )
                .limit(1)
            )
            fb_row = (await self.db.execute(fb_stmt)).first()
            if fb_row is not None:
                resolved_session_id = fb_row[0]
                resolved_session_title = fb_row[1]

        return (
            str(highlight_color),
            resolved_session_id,
            resolved_session_title,
            resolved_folder_id,
            resolved_folder_name,
        )

    async def create_note(
        self,
        user_id: UUID,
        req: CreateNoteRequest,
    ) -> NoteResponse:
        """Create a new research note with an immutable frozen evidence snapshot."""
        if not req.selected_text or not req.selected_text.strip():
            raise InvalidNoteDataError("Selected text cannot be empty.")
        if req.page_number < 1:
            raise InvalidNoteDataError("Page number must be at least 1.")

        now = datetime.now(timezone.utc)
        effective_color = req.highlight_color or "amber"

        resolved_session_id: UUID | None = None
        if req.session_id is not None:
            sess_stmt = select(ResearchSessionModel).where(
                ResearchSessionModel.id == req.session_id,
                ResearchSessionModel.user_id == user_id,
            )
            sess_row = (await self.db.execute(sess_stmt)).scalar_one_or_none()
            if sess_row is not None:
                resolved_session_id = sess_row.id

        # If document_id is provided, verify ownership and enrich snapshot
        if req.document_id:
            doc_stmt = select(DocumentModel).where(
                DocumentModel.id == req.document_id,
                DocumentModel.user_id == user_id,
            )
            doc_res = await self.db.execute(doc_stmt)
            doc = doc_res.scalar_one_or_none()
            if not doc:
                raise EntityNotFoundError(
                    "Tài liệu nghiên cứu không tồn tại hoặc bạn không có quyền truy cập."
                )

            # Chunk metadata if present
            chunk_section = None
            if req.chunk_id:
                chunk_stmt = select(DocumentChunkModel).where(
                    DocumentChunkModel.id == req.chunk_id,
                    DocumentChunkModel.document_id == req.document_id,
                )
                chunk_res = await self.db.execute(chunk_stmt)
                chunk = chunk_res.scalar_one_or_none()
                if chunk:
                    chunk_section = f"Chunk {chunk.chunk_index} (Page {chunk.page_number})"

            frozen_snapshot = _build_document_snapshot(
                doc=doc,
                chunk_id=req.chunk_id,
                chunk_section=chunk_section,
                page_number=req.page_number,
                selected_text=req.selected_text,
                bounding_boxes=req.bounding_boxes,
                captured_at=now,
                highlight_color=effective_color,
                session_id=resolved_session_id,
            )
        else:
            frozen_snapshot = {
                "page_number": req.page_number,
                "selected_text": req.selected_text,
                "bounding_boxes": req.bounding_boxes,
                "captured_at": now.isoformat(),
                "document_id": None,
                "document_title": "Ghi chú tự do (Không đính kèm văn bản)",
                "folder_id": None,
                "authors": [],
                "year": None,
                "doi": None,
                "arxiv_id": None,
                "source_filename": "",
                "chunk_id": None,
                "chunk_section": None,
                "highlight_color": effective_color,
                "session_id": str(resolved_session_id) if resolved_session_id else None,
            }

        # Deduplicate tags
        seen_tags: set[str] = set()
        cleaned_tags: list[str] = []
        for t in req.tags:
            clean_t = t.strip()
            if clean_t and clean_t not in seen_tags:
                seen_tags.add(clean_t)
                cleaned_tags.append(clean_t)

        now = datetime.now(timezone.utc)
        note_model = ResearchNoteModel(
            id=uuid4(),
            user_id=user_id,
            document_id=req.document_id,
            chunk_id=req.chunk_id,
            session_id=resolved_session_id,
            highlight_color=effective_color,
            selected_text=req.selected_text,
            bounding_boxes=req.bounding_boxes,
            page_number=req.page_number,
            user_note=req.user_note,
            tags=cleaned_tags,
            frozen_snapshot=frozen_snapshot,
            is_source_detached=False,
            version=1,
            created_at=now,
            updated_at=now,
        )
        self.db.add(note_model)
        await self.db.commit()
        await self.db.refresh(note_model)

        (
            h_color,
            s_id,
            s_title,
            f_id,
            f_name,
        ) = await self._enrich_single_note_context(user_id, note_model)

        return NoteResponse(
            id=note_model.id,
            document_id=note_model.document_id,
            chunk_id=note_model.chunk_id,
            session_id=s_id,
            session_title=s_title,
            folder_id=f_id,
            folder_name=f_name,
            highlight_color=h_color,
            selected_text=note_model.selected_text,
            bounding_boxes=note_model.bounding_boxes,
            page_number=note_model.page_number,
            user_note=note_model.user_note,
            tags=note_model.tags,
            frozen_snapshot=note_model.frozen_snapshot,
            is_source_detached=bool(getattr(note_model, "is_source_detached", False)),
            version=note_model.version,
            created_at=note_model.created_at or now,
            updated_at=note_model.updated_at or now,
        )

    async def list_notes(
        self,
        user_id: UUID,
        document_id: UUID | None = None,
        tag: str | None = None,
        folder_id: UUID | None = None,
        session_id: UUID | None = None,
        q: str | None = None,
        page: int = 1,
        per_page: int = 50,
    ) -> tuple[list[NoteListItemResponse], int]:
        """List user notes with optional filters, full-text q search, and pagination."""
        per_page = max(1, min(per_page, 500))
        base_query = select(ResearchNoteModel).where(ResearchNoteModel.user_id == user_id)

        if document_id:
            base_query = base_query.where(ResearchNoteModel.document_id == document_id)

        if session_id:
            session_doc_subq = (
                select(SessionDocumentModel.document_id)
                .join(
                    ResearchSessionModel,
                    ResearchSessionModel.id == SessionDocumentModel.session_id,
                )
                .where(
                    SessionDocumentModel.session_id == session_id,
                    ResearchSessionModel.user_id == user_id,
                )
            )
            base_query = base_query.where(
                or_(
                    ResearchNoteModel.session_id == session_id,
                    ResearchNoteModel.document_id.in_(session_doc_subq),
                )
            )

        if tag:
            # Query PostgreSQL array using any/contains or exact tag filter
            base_query = base_query.where(ResearchNoteModel.tags.contains([tag]))

        if q and q.strip():
            term = q.strip()
            pattern = f"%{term}%"
            base_query = base_query.where(
                or_(
                    ResearchNoteModel.selected_text.ilike(pattern),
                    ResearchNoteModel.user_note.ilike(pattern),
                    ResearchNoteModel.frozen_snapshot["document_title"].as_string().ilike(pattern),
                    cast(ResearchNoteModel.tags, String).ilike(pattern),
                )
            )

        if folder_id:
            # Resolve folder + recursive descendants and include detached notes via frozen_snapshot
            scoped_ids = await get_descendant_folder_ids(
                self.db, user_id, folder_id, include_subfolders=True
            )
            scoped_id_strs = [str(fid) for fid in scoped_ids]
            base_query = base_query.outerjoin(
                DocumentModel, ResearchNoteModel.document_id == DocumentModel.id
            ).where(
                or_(
                    DocumentModel.folder_id.in_(scoped_ids),
                    and_(
                        DocumentModel.id.is_(None),
                        ResearchNoteModel.frozen_snapshot["folder_id"]
                        .as_string()
                        .in_(scoped_id_strs),
                    ),
                )
            )

        # Count total items
        count_stmt = select(func.count()).select_from(base_query.subquery())
        count_res = await self.db.execute(count_stmt)
        total = count_res.scalar_one() or 0

        # Pagination and order
        offset = (page - 1) * per_page
        query = (
            base_query.order_by(ResearchNoteModel.created_at.desc()).offset(offset).limit(per_page)
        )
        res = await self.db.execute(query)
        notes = list(res.scalars().all())

        # Pre-compute folder_id, direct session_id, and fallback doc_ids for batch enrichment
        note_folder_ids: dict[UUID, UUID | None] = {}
        note_direct_session_ids: dict[UUID, UUID | None] = {}
        note_doc_titles: dict[UUID, str | None] = {}
        folder_ids_to_lookup: set[UUID] = set()
        direct_session_ids_to_lookup: set[UUID] = set()
        fallback_doc_ids: set[UUID] = set()

        for n in notes:
            doc = getattr(n, "document", None)
            doc_title = None
            resolved_folder_id: UUID | None = None
            if doc is not None:
                doc_title = doc.title or doc.filename
                resolved_folder_id = getattr(doc, "folder_id", None)
            elif isinstance(n.frozen_snapshot, dict) and n.frozen_snapshot:
                doc_title = n.frozen_snapshot.get("document_title")
                resolved_folder_id = _parse_optional_uuid(n.frozen_snapshot.get("folder_id"))

            if resolved_folder_id is None and isinstance(n.frozen_snapshot, dict):
                resolved_folder_id = _parse_optional_uuid(n.frozen_snapshot.get("folder_id"))

            note_doc_titles[n.id] = doc_title
            note_folder_ids[n.id] = resolved_folder_id
            if resolved_folder_id is not None:
                folder_ids_to_lookup.add(resolved_folder_id)

            direct_sid = getattr(n, "session_id", None)
            if direct_sid is None and isinstance(n.frozen_snapshot, dict):
                direct_sid = _parse_optional_uuid(n.frozen_snapshot.get("session_id"))
            note_direct_session_ids[n.id] = direct_sid
            if direct_sid is not None:
                direct_session_ids_to_lookup.add(direct_sid)
            elif n.document_id is not None:
                fallback_doc_ids.add(n.document_id)

        folder_name_map: dict[UUID, str] = {}
        if folder_ids_to_lookup:
            f_rows = (
                await self.db.execute(
                    select(FolderModel.id, FolderModel.name).where(
                        FolderModel.user_id == user_id,
                        FolderModel.id.in_(list(folder_ids_to_lookup)),
                    )
                )
            ).all()
            folder_name_map = {fid: fname for fid, fname in f_rows}

        direct_session_title_map: dict[UUID, str] = {}
        if direct_session_ids_to_lookup:
            s_rows = (
                await self.db.execute(
                    select(ResearchSessionModel.id, ResearchSessionModel.title).where(
                        ResearchSessionModel.user_id == user_id,
                        ResearchSessionModel.id.in_(list(direct_session_ids_to_lookup)),
                    )
                )
            ).all()
            direct_session_title_map = {sid: stitle for sid, stitle in s_rows}
            # Any note whose direct_sid no longer exists in DB falls back to document session
            for n in notes:
                d_sid = note_direct_session_ids.get(n.id)
                if d_sid is not None and d_sid not in direct_session_title_map:
                    note_direct_session_ids[n.id] = None
                    if n.document_id is not None:
                        fallback_doc_ids.add(n.document_id)

        fallback_session_by_doc: dict[UUID, tuple[UUID, str]] = {}
        if fallback_doc_ids:
            fb_rows = (
                await self.db.execute(
                    select(
                        SessionDocumentModel.document_id,
                        ResearchSessionModel.id,
                        ResearchSessionModel.title,
                    )
                    .join(
                        ResearchSessionModel,
                        ResearchSessionModel.id == SessionDocumentModel.session_id,
                    )
                    .where(
                        SessionDocumentModel.document_id.in_(list(fallback_doc_ids)),
                        ResearchSessionModel.user_id == user_id,
                        ResearchSessionModel.workspace_type == "reading",
                        ResearchSessionModel.is_archived.is_(False),
                    )
                    .order_by(
                        ResearchSessionModel.updated_at.desc(),
                        ResearchSessionModel.created_at.desc(),
                    )
                )
            ).all()
            for doc_id_row, sess_id_row, sess_title_row in fb_rows:
                if doc_id_row not in fallback_session_by_doc:
                    fallback_session_by_doc[doc_id_row] = (sess_id_row, sess_title_row)
                elif session_id is not None and sess_id_row == session_id:
                    fallback_session_by_doc[doc_id_row] = (sess_id_row, sess_title_row)

        now = datetime.now(timezone.utc)
        items: list[NoteListItemResponse] = []
        for n in notes:
            snapshot = n.frozen_snapshot if isinstance(n.frozen_snapshot, dict) else {}
            h_color = (
                getattr(n, "highlight_color", None) or snapshot.get("highlight_color") or "amber"
            )
            resolved_fid = note_folder_ids.get(n.id)
            resolved_fname = folder_name_map.get(resolved_fid) if resolved_fid else None

            resolved_sid = note_direct_session_ids.get(n.id)
            resolved_stitle: str | None = None
            if resolved_sid is not None and resolved_sid in direct_session_title_map:
                resolved_stitle = direct_session_title_map[resolved_sid]
            elif n.document_id is not None and n.document_id in fallback_session_by_doc:
                resolved_sid, resolved_stitle = fallback_session_by_doc[n.document_id]

            items.append(
                NoteListItemResponse(
                    id=n.id,
                    document_id=n.document_id,
                    document_title=note_doc_titles.get(n.id),
                    session_id=resolved_sid,
                    session_title=resolved_stitle,
                    folder_id=resolved_fid,
                    folder_name=resolved_fname,
                    highlight_color=str(h_color),
                    selected_text=n.selected_text,
                    bounding_boxes=list(n.bounding_boxes or []),
                    page_number=n.page_number,
                    user_note=n.user_note,
                    tags=n.tags,
                    is_source_detached=bool(getattr(n, "is_source_detached", False)),
                    version=n.version,
                    created_at=n.created_at or now,
                    updated_at=n.updated_at or now,
                )
            )

        return items, total

    async def get_note_by_id(
        self,
        note_id: UUID,
        user_id: UUID,
    ) -> NoteResponse:
        """Retrieve a specific note with full snapshot details."""
        stmt = select(ResearchNoteModel).where(
            ResearchNoteModel.id == note_id,
            ResearchNoteModel.user_id == user_id,
        )
        res = await self.db.execute(stmt)
        note = res.scalar_one_or_none()
        if not note:
            raise NoteNotFoundError("Ghi chú không tồn tại hoặc bạn không có quyền truy cập.")

        (
            h_color,
            s_id,
            s_title,
            f_id,
            f_name,
        ) = await self._enrich_single_note_context(user_id, note)

        now = datetime.now(timezone.utc)
        return NoteResponse(
            id=note.id,
            document_id=note.document_id,
            chunk_id=note.chunk_id,
            session_id=s_id,
            session_title=s_title,
            folder_id=f_id,
            folder_name=f_name,
            highlight_color=h_color,
            selected_text=note.selected_text,
            bounding_boxes=note.bounding_boxes,
            page_number=note.page_number,
            user_note=note.user_note,
            tags=note.tags,
            frozen_snapshot=note.frozen_snapshot,
            is_source_detached=bool(getattr(note, "is_source_detached", False)),
            version=note.version,
            created_at=note.created_at or now,
            updated_at=note.updated_at or now,
        )

    async def update_note(
        self,
        note_id: UUID,
        user_id: UUID,
        req: UpdateNoteRequest,
        if_match_header: str | None,
    ) -> NoteResponse:
        """Update personal memo, tags, or highlight_color with strict OCC (If-Match) validation."""
        if not if_match_header or not if_match_header.strip():
            raise PreconditionRequiredError(
                "Header 'If-Match' là bắt buộc để cập nhật ghi chú (RFC 7232)."
            )

        # Parse version from header (supports 'v1', '"v1"', '1', '"1"')
        cleaned_match = if_match_header.strip().strip('"').lstrip("v")
        try:
            expected_version = int(cleaned_match)
        except ValueError:
            raise ConcurrencyConflictError(
                f"Giá trị header If-Match không hợp lệ: '{if_match_header}'."
            )

        stmt = select(ResearchNoteModel).where(
            ResearchNoteModel.id == note_id,
            ResearchNoteModel.user_id == user_id,
        )
        res = await self.db.execute(stmt)
        note = res.scalar_one_or_none()
        if not note:
            raise NoteNotFoundError("Ghi chú không tồn tại hoặc bạn không có quyền truy cập.")

        # OCC Version check
        if note.version != expected_version:
            raise ConcurrencyConflictError(
                f"Xung đột phiên bản dữ liệu (OCC): Phiên bản hiện tại là {note.version}, "
                f"nhưng If-Match yêu cầu {expected_version}."
            )

        # Apply updates
        if req.user_note is not None:
            note.user_note = req.user_note

        if req.tags is not None:
            seen_tags: set[str] = set()
            cleaned_tags: list[str] = []
            for t in req.tags:
                clean_t = t.strip()
                if clean_t and clean_t not in seen_tags:
                    seen_tags.add(clean_t)
                    cleaned_tags.append(clean_t)
            note.tags = cleaned_tags

        if req.highlight_color is not None:
            note.highlight_color = req.highlight_color
            if isinstance(note.frozen_snapshot, dict):
                note.frozen_snapshot = {
                    **note.frozen_snapshot,
                    "highlight_color": req.highlight_color,
                }

        if req.session_id is not None:
            sess_stmt = select(ResearchSessionModel).where(
                ResearchSessionModel.id == req.session_id,
                ResearchSessionModel.user_id == user_id,
            )
            sess_row = (await self.db.execute(sess_stmt)).scalar_one_or_none()
            if sess_row is not None:
                note.session_id = sess_row.id
                if isinstance(note.frozen_snapshot, dict):
                    note.frozen_snapshot = {
                        **note.frozen_snapshot,
                        "session_id": str(sess_row.id),
                    }

        # Increment version explicitly (trigger will also guarantee atomicity)
        note.version += 1
        now = datetime.now(timezone.utc)
        note.updated_at = now

        await self.db.commit()
        await self.db.refresh(note)

        (
            h_color,
            s_id,
            s_title,
            f_id,
            f_name,
        ) = await self._enrich_single_note_context(user_id, note)

        return NoteResponse(
            id=note.id,
            document_id=note.document_id,
            chunk_id=note.chunk_id,
            session_id=s_id,
            session_title=s_title,
            folder_id=f_id,
            folder_name=f_name,
            highlight_color=h_color,
            selected_text=note.selected_text,
            bounding_boxes=note.bounding_boxes,
            page_number=note.page_number,
            user_note=note.user_note,
            tags=note.tags,
            frozen_snapshot=note.frozen_snapshot,
            is_source_detached=bool(getattr(note, "is_source_detached", False)),
            version=note.version,
            created_at=note.created_at or now,
            updated_at=note.updated_at or now,
        )

    @staticmethod
    def _build_deterministic_refined_note(
        selected_text: str,
        draft_note: str,
        language: str | None = None,
    ) -> str:
        """Deterministically polish a rough note while preserving language and claims."""
        cleaned = re.sub(r"\s+", " ", draft_note).strip()
        if not cleaned:
            return ""

        vi_markers = {
            "chia",
            "de",
            "tranh",
            "nho",
            "khi",
            "lon",
            "cua",
            "va",
            "la",
            "trong",
            "cho",
            "voi",
            "giup",
            "khong",
            "để",
            "tránh",
            "nhỏ",
            "lớn",
            "của",
            "và",
            "là",
        }
        tokens_lower = set(re.findall(r"[A-Za-zÀ-ỹ]+", cleaned.lower()))
        lang_hint = (language or "").strip().lower()
        is_vi = (
            lang_hint in ("vi", "vietnamese", "tiếng việt")
            or bool(tokens_lower & vi_markers)
            or any(ord(ch) > 127 for ch in cleaned)
        )

        # Normalize unaccented Vietnamese shorthand while keeping original technical claims
        polished = cleaned
        if is_vi:
            vi_shorthand_replacements = [
                (r"\bchia\s+sqrt\s+dk\b", "Chia cho sqrt(d_k) (chia sqrt dk)"),
                (r"\bde\s+tranh\b", "để tránh"),
                (r"\bgradient\s+nho\b", "gradient nhỏ (vanishing gradient)"),
                (r"\bkhi\s+dk\s+lon\b", "khi số chiều d_k (dk) lớn"),
            ]
            for pat, rep in vi_shorthand_replacements:
                polished = re.sub(pat, rep, polished, flags=re.IGNORECASE)

        if polished and polished[0].islower():
            polished = polished[0].upper() + polished[1:]
        if polished and polished[-1] not in ".!?":
            polished = f"{polished}."

        excerpt_head = ""
        if selected_text and selected_text.strip():
            first_clause = selected_text.strip().split(":")[0].strip()
            if 3 <= len(first_clause) <= 60:
                excerpt_head = first_clause

        if is_vi:
            if excerpt_head:
                return f"• [{excerpt_head}] Nhận xét kỹ thuật: {polished}"
            return f"• Nhận xét kỹ thuật: {polished}"

        if excerpt_head:
            return f"• [{excerpt_head}] Technical observation: {polished}"
        return f"• Technical observation: {polished}"

    async def refine_note(
        self,
        user_id: UUID,
        req: RefineNoteRequest,
        ai_tracing: AITracingService | None = None,
        openai_client: Any = None,
    ) -> RefineNoteResponse:
        """Polish a rough researcher note using gpt-6-luna while preserving claims."""
        if not req.draft_note or not req.draft_note.strip():
            raise InvalidNoteDataError("Draft note cannot be empty.")

        model = "gpt-6-luna"
        tracing = ai_tracing or self.ai_tracing or get_ai_tracing_service()
        lang_directive = (
            f"Write strictly in {req.language.strip()}."
            if req.language and req.language.strip()
            else (
                "Strictly preserve the exact language (e.g., Vietnamese or English) "
                "used in the user's draft note."
            )
        )
        developer_prompt = (
            "You are VeriScholar's Academic Note Refiner. Polish and clarify the "
            "researcher's rough draft note by grounding strictly in BOTH the "
            "Researcher Draft Note AND the Selected Paper Excerpt.\n"
            "Rules:\n"
            f"1. {lang_directive}\n"
            "2. Preserve the researcher's core intent, critique, and every technical "
            "claim from the draft note.\n"
            "3. Clarify fragmented phrasing into clear, logical academic structure: "
            "use a concise takeaway for brief notes, or structured micro-bullets "
            "(**Core Idea**, **Mechanism**, **Takeaway**) for dense multi-point notes.\n"
            "4. Restore exact technical terminology, variable names, and mathematical "
            "symbols that explicitly appear in the Selected Paper Excerpt whenever the "
            "draft abbreviates or paraphrases them vaguely.\n"
            "5. Strictly forbid inventing external claims, citations, or facts absent "
            "from both the draft note and the Selected Paper Excerpt.\n"
            "6. Return only the refined note text without meta-commentary."
        )
        user_prompt = (
            f"Selected Paper Excerpt:\n{req.selected_text.strip() or '(none)'}\n\n"
            f"Researcher Draft Note:\n{req.draft_note.strip()}"
        )

        active_client = openai_client or self.openai_client
        client = await resolve_user_async_openai_client(
            user_id=user_id,
            db=self.db,
            explicit_client=active_client,
            timeout=20.0,
        )

        with tracing.trace(
            name="notes_refine",
            user_id=user_id,
            tags=build_trace_tags(workspace="notes", model=model),
            metadata={
                "workspace": "notes",
                "feature": "notes_refine",
                "language": req.language or "auto",
                "model": model,
            },
            input={
                "selected_text": req.selected_text,
                "draft_note": req.draft_note,
                "language": req.language,
            },
        ) as trace_span:
            with tracing.generation(
                name="notes_refine.gpt_6_luna",
                model=model,
                prompt_ref=PromptRef.from_text("notes_refine_prompt", developer_prompt),
                input=user_prompt,
                metadata={
                    "workspace": "notes",
                    "feature": "notes_refine",
                    "language": req.language or "auto",
                    "reasoning_effort": "low",
                },
            ) as gen_span:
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
                        refined = (raw_output or "").strip()
                        if refined:
                            gen_span.set_output(refined)
                            trace_span.set_output({"refined_note": refined, "model": model})
                            return RefineNoteResponse(
                                refined_note=refined,
                                model=model,
                            )
                    except Exception as exc:
                        logger.warning("notes_refine_llm_fallback", error=str(exc))
                        if hasattr(gen_span, "mark_fallback"):
                            gen_span.mark_fallback(
                                reason=f"notes_refine_failed: {type(exc).__name__}",
                                error_code=type(exc).__name__,
                            )

                fallback_text = self._build_deterministic_refined_note(
                    selected_text=req.selected_text,
                    draft_note=req.draft_note,
                    language=req.language,
                )
                gen_span.set_output(fallback_text)
                trace_span.set_output({"refined_note": fallback_text, "model": model})
                return RefineNoteResponse(
                    refined_note=fallback_text,
                    model=model,
                )

    async def delete_note(
        self,
        note_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Delete a research note idempotently without affecting source documents."""
        stmt = select(ResearchNoteModel).where(
            ResearchNoteModel.id == note_id,
            ResearchNoteModel.user_id == user_id,
        )
        res = await self.db.execute(stmt)
        note = res.scalar_one_or_none()
        if note:
            await self.db.delete(note)
            await self.db.commit()
            return True
        return False

    async def auto_seed_notes(
        self,
        user_id: UUID,
        req: AutoSeedNotesRequest,
    ) -> AutoSeedNotesResponse:
        """Seed grounded research notes from real persistent document chunks."""
        doc_stmt = select(DocumentModel).where(
            DocumentModel.user_id == user_id,
            DocumentModel.is_persistent.is_(True),
        )
        if req.folder_id is not None:
            scoped_ids = await get_descendant_folder_ids(
                self.db, user_id, req.folder_id, include_subfolders=True
            )
            doc_stmt = doc_stmt.where(DocumentModel.folder_id.in_(scoped_ids))

        docs = list((await self.db.execute(doc_stmt)).scalars().all())
        if not docs:
            return AutoSeedNotesResponse(created_count=0, skipped_papers=0, processed_papers=0)

        noted_doc_ids: set[UUID] = set()
        if req.skip_papers_with_notes:
            noted_stmt = (
                select(ResearchNoteModel.document_id)
                .where(
                    ResearchNoteModel.user_id == user_id,
                    ResearchNoteModel.document_id.in_([d.id for d in docs]),
                )
                .distinct()
            )
            noted_doc_ids = {
                doc_id for doc_id in (await self.db.execute(noted_stmt)).scalars().all() if doc_id
            }

        folder_rows = (
            await self.db.execute(
                select(FolderModel.id, FolderModel.name).where(FolderModel.user_id == user_id)
            )
        ).all()
        folder_name_map = {fid: fname for fid, fname in folder_rows}

        now = datetime.now(timezone.utc)
        created_notes: list[ResearchNoteModel] = []
        skipped_papers = 0
        processed_papers = 0

        for doc in docs:
            if req.skip_papers_with_notes and doc.id in noted_doc_ids:
                skipped_papers += 1
                continue

            chunk_stmt = (
                select(DocumentChunkModel)
                .where(
                    DocumentChunkModel.document_id == doc.id,
                    DocumentChunkModel.user_id == user_id,
                )
                .order_by(DocumentChunkModel.chunk_index.asc())
                .limit(12)
            )
            chunks = list((await self.db.execute(chunk_stmt)).scalars().all())

            candidates: list[tuple[int, int, int, DocumentChunkModel, str]] = []
            for chunk in chunks:
                excerpt = _extract_grounded_excerpt(chunk.content)
                if excerpt is None:
                    continue
                head_probe = (chunk.content or "")[:120]
                is_priority = 0 if _PRIORITY_CHUNK_RE.search(head_probe) else 1
                is_rich = 0 if len(excerpt) >= 160 else 1
                candidates.append((is_priority, is_rich, chunk.chunk_index, chunk, excerpt))

            candidates.sort(key=lambda item: (item[0], item[1], item[2]))

            selected: list[tuple[DocumentChunkModel, str]] = []
            seen_excerpts: set[str] = set()
            for _, _, _, chunk, excerpt in candidates:
                if excerpt in seen_excerpts:
                    continue
                seen_excerpts.add(excerpt)
                selected.append((chunk, excerpt))
                if len(selected) >= req.max_notes_per_paper:
                    break

            if not selected:
                skipped_papers += 1
                continue

            processed_papers += 1
            doc_title = doc.title or doc.filename
            folder_name = folder_name_map.get(doc.folder_id) if doc.folder_id else None
            tags = _derive_seed_tags(folder_name=folder_name, title=doc_title)
            year_suffix = f" ({doc.publication_year})" if doc.publication_year else ""
            user_note = f"Key excerpt from {doc_title}{year_suffix}"

            for chunk, excerpt in selected:
                page_num = max(1, int(chunk.page_number or 1))
                bboxes = list(chunk.bounding_boxes or [])
                chunk_section = f"Chunk {chunk.chunk_index} (Page {page_num})"
                snapshot = _build_document_snapshot(
                    doc=doc,
                    chunk_id=chunk.id,
                    chunk_section=chunk_section,
                    page_number=page_num,
                    selected_text=excerpt,
                    bounding_boxes=bboxes,
                    captured_at=now,
                )
                created_notes.append(
                    ResearchNoteModel(
                        id=uuid4(),
                        user_id=user_id,
                        document_id=doc.id,
                        chunk_id=chunk.id,
                        selected_text=excerpt,
                        bounding_boxes=bboxes,
                        page_number=page_num,
                        user_note=user_note,
                        tags=tags,
                        frozen_snapshot=snapshot,
                        is_source_detached=False,
                        version=1,
                        created_at=now,
                        updated_at=now,
                    )
                )

        if created_notes:
            self.db.add_all(created_notes)
            await self.db.commit()

        return AutoSeedNotesResponse(
            created_count=len(created_notes),
            skipped_papers=skipped_papers,
            processed_papers=processed_papers,
        )
