"""Application service for Research Notes management (CRUD, OCC, Filters, Snapshots)."""

import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.note import ResearchNoteModel
from api.schemas.note import (
    AutoSeedNotesRequest,
    AutoSeedNotesResponse,
    CreateNoteRequest,
    NoteListItemResponse,
    NoteResponse,
    UpdateNoteRequest,
)
from api.services.folder_service import get_descendant_folder_ids
from core.domain.exceptions import (
    ConcurrencyConflictError,
    EntityNotFoundError,
    InvalidNoteDataError,
    NoteNotFoundError,
    PreconditionRequiredError,
)
from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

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
    """Build deduplicated lowercase tags from folder slug and key title terms."""
    tags: list[str] = ["auto-seeded"]
    seen: set[str] = {"auto-seeded"}

    if folder_name and folder_name.strip():
        slug = re.sub(r"[\W_]+", "-", folder_name.strip().lower(), flags=re.UNICODE).strip("-")
        if slug and slug not in seen:
            seen.add(slug)
            tags.append(slug)

    if title and title.strip():
        keyword_count = 0
        for word in re.findall(r"[^\W_]+", title.lower(), flags=re.UNICODE):
            if len(word) < 3 or word in _TAG_STOPWORDS or word.isdigit():
                continue
            if word not in seen:
                seen.add(word)
                tags.append(word)
                keyword_count += 1
                if keyword_count >= 3:
                    break

    return tags


def _build_document_snapshot(
    *,
    doc: DocumentModel,
    chunk_id: UUID | None,
    chunk_section: str | None,
    page_number: int,
    selected_text: str,
    bounding_boxes: list[list[float | int]],
    captured_at: datetime,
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
    }


class NoteService:
    """Orchestrates Research Note CRUD, frozen evidence preservation, and OCC."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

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

        return NoteResponse(
            id=note_model.id,
            document_id=note_model.document_id,
            chunk_id=note_model.chunk_id,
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
        q: str | None = None,
        page: int = 1,
        per_page: int = 50,
    ) -> tuple[list[NoteListItemResponse], int]:
        """List user notes with optional filters, full-text q search, and pagination."""
        base_query = select(ResearchNoteModel).where(ResearchNoteModel.user_id == user_id)

        if document_id:
            base_query = base_query.where(ResearchNoteModel.document_id == document_id)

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

        now = datetime.now(timezone.utc)
        items: list[NoteListItemResponse] = []
        for n in notes:
            doc = getattr(n, "document", None)
            doc_title = None
            resolved_folder_id: UUID | None = None
            if doc is not None:
                doc_title = doc.title or doc.filename
                resolved_folder_id = getattr(doc, "folder_id", None)
            elif isinstance(n.frozen_snapshot, dict) and n.frozen_snapshot:
                doc_title = n.frozen_snapshot.get("document_title")
                raw_fid = n.frozen_snapshot.get("folder_id")
                if isinstance(raw_fid, UUID):
                    resolved_folder_id = raw_fid
                elif isinstance(raw_fid, str) and raw_fid.strip():
                    try:
                        resolved_folder_id = UUID(raw_fid.strip())
                    except ValueError:
                        resolved_folder_id = None

            items.append(
                NoteListItemResponse(
                    id=n.id,
                    document_id=n.document_id,
                    document_title=doc_title,
                    selected_text=n.selected_text,
                    bounding_boxes=list(n.bounding_boxes or []),
                    page_number=n.page_number,
                    user_note=n.user_note,
                    tags=n.tags,
                    folder_id=resolved_folder_id,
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

        now = datetime.now(timezone.utc)
        return NoteResponse(
            id=note.id,
            document_id=note.document_id,
            chunk_id=note.chunk_id,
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
        """Update personal memo or tags with strict OCC (If-Match) validation."""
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

        # Increment version explicitly (trigger will also guarantee atomicity)
        note.version += 1
        now = datetime.now(timezone.utc)
        note.updated_at = now

        await self.db.commit()
        await self.db.refresh(note)

        return NoteResponse(
            id=note.id,
            document_id=note.document_id,
            chunk_id=note.chunk_id,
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
