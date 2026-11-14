"""Shared helper to materialize and ingest a ReferenceItemModel into a DocumentModel cleanly."""

from __future__ import annotations

import contextlib
from datetime import datetime, timezone
from uuid import UUID, uuid4

import structlog
from api.db.models.document import DocumentModel
from api.db.models.reference import ReferenceItemModel
from api.services.document_service import DocumentService
from core.ports.academic_resolver import IAcademicSearchResolverPort
from core.services.exa_resolver import resolve_open_access_pdf_url
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger(__name__)


def resolve_reference_pdf_url(ref_item: ReferenceItemModel) -> str | None:
    """Resolve an open-access PDF URL from a reference's arXiv ID or raw citation text."""
    if ref_item.arxiv_id:
        return f"https://arxiv.org/pdf/{ref_item.arxiv_id}.pdf"
    if ref_item.raw_text:
        pdf_url, _ = resolve_open_access_pdf_url(ref_item.raw_text)
        return pdf_url
    return None


async def get_or_create_reference_document(
    db: AsyncSession,
    *,
    ref_item: ReferenceItemModel,
    user_id: UUID,
    is_persistent: bool = False,
    is_starred: bool = False,
) -> tuple[DocumentModel, str | None, bool]:
    """Fetch existing resolved DocumentModel or materialize a new one from ReferenceItemModel.

    Returns:
        Tuple of ``(document, pdf_url, created_new)``.
    """
    pdf_url = resolve_reference_pdf_url(ref_item)
    if ref_item.resolved_document_id:
        existing = await db.get(DocumentModel, ref_item.resolved_document_id)
        if existing is not None and existing.user_id == user_id:
            return existing, pdf_url, False

    is_open = bool(pdf_url)
    doc_status = "parsing" if is_open else "abstract_only"
    access_status = "open_access_pdf" if is_open else "paywalled"
    ref_idx = ref_item.ref_index
    title = ref_item.parsed_title or f"Reference [{ref_idx}]"
    now = datetime.now(timezone.utc)

    target_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename=f"reference_{ref_idx}.pdf" if is_open else f"reference_{ref_idx}",
        title=title,
        authors=ref_item.parsed_authors or [],
        publication_year=ref_item.parsed_year,
        doi=ref_item.doi,
        content_hash=f"cas_ref_{uuid4().hex[:16]}",
        file_size_bytes=0,
        status=doc_status,
        stage="ready" if doc_status == "abstract_only" else "downloading",
        progress=100 if doc_status == "abstract_only" else 10,
        access_status=access_status,
        parsed_metadata=({"abstract": ref_item.raw_text} if doc_status == "abstract_only" else {}),
        is_persistent=is_persistent,
        is_starred=is_starred,
        starred_at=now if is_starred else None,
    )
    db.add(target_doc)
    await db.flush()
    ref_item.resolved_document_id = target_doc.id
    return target_doc, pdf_url, True


async def ingest_reference_tier2_background(
    document_id: UUID,
    user_id: UUID,
    pdf_url: str | None,
    doc_service: DocumentService,
    raw_text: str | None = None,
    doi: str | None = None,
    arxiv_id: str | None = None,
    title: str | None = None,
    resolver: IAcademicSearchResolverPort | None = None,
    db: AsyncSession | None = None,
) -> None:
    """Download PDF and parse chunks/embeddings asynchronously using independent session."""
    from core.domain.entities.reference import ExtractedReference, ParsedReferenceInfo

    if db is not None:
        session_ctx = contextlib.nullcontext(db)
    else:
        from api.db.session import AsyncSessionLocal

        session_ctx = AsyncSessionLocal()

    async with session_ctx as session:
        stmt = select(DocumentModel).where(
            DocumentModel.id == document_id,
            DocumentModel.user_id == user_id,
        )
        doc = (await session.execute(stmt)).scalar_one_or_none()
        if not doc or doc.status == "ready":
            return

        # Multi-Source Resolver lookup if pdf_url is missing
        if not pdf_url:
            try:
                active_resolver = resolver
                if active_resolver is None:
                    from api.deps import get_academic_resolver

                    active_resolver = get_academic_resolver()

                ref_raw = raw_text or doc.title or ""
                if not raw_text and isinstance(doc.parsed_metadata, dict):
                    ref_raw = doc.parsed_metadata.get("abstract") or ref_raw

                extracted_ref = ExtractedReference(
                    ref_index=1,
                    raw_text=ref_raw,
                    parsed=ParsedReferenceInfo(
                        title=title or doc.title,
                        doi=doi or doc.doi,
                        arxiv_id=arxiv_id,
                    ),
                )
                resolved = await active_resolver.resolve_reference(extracted_ref)
                if resolved:
                    if resolved.open_access_pdf_url:
                        pdf_url = resolved.open_access_pdf_url
                    if resolved.abstract:
                        metadata = dict(doc.parsed_metadata or {})
                        metadata["abstract"] = resolved.abstract
                        doc.parsed_metadata = metadata
                    if resolved.title and (not doc.title or doc.title.startswith("Reference [")):
                        doc.title = resolved.title
                    if resolved.authors and not doc.authors:
                        doc.authors = resolved.authors
                    if resolved.year and not doc.publication_year:
                        doc.publication_year = resolved.year
                    if resolved.doi and not doc.doi:
                        doc.doi = resolved.doi
                    await session.commit()
            except Exception as exc:
                logger.warning(
                    "ingest_reference_tier2_background_resolve_failed",
                    document_id=str(document_id),
                    error=str(exc),
                )

        if pdf_url:
            res = await doc_service.ingest_pdf_from_url(pdf_url, db=session)
            if res:
                content_hash, file_size_bytes = res
                doc.content_hash = content_hash
                doc.file_size_bytes = file_size_bytes
                doc.status = "processing"
                doc.access_status = "open_access_pdf"
                await session.commit()
                await doc_service.parse_document_background(document_id, user_id)
                return

        doc.status = "abstract_only"
        doc.access_status = "paywalled"
        await session.commit()
