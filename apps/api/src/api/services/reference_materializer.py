"""Shared helper to materialize and ingest a ReferenceItemModel into a DocumentModel cleanly."""

from __future__ import annotations

import contextlib
import inspect
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID, uuid4

import structlog
from api.db.models.document import DocumentModel
from api.db.models.reference import ReferenceItemModel
from api.services.document_service import DocumentService
from core.ports.academic_resolver import IAcademicSearchResolverPort
from core.services.exa_resolver import resolve_open_access_pdf_url
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger(__name__)


def resolve_reference_pdf_url(ref_item: ReferenceItemModel) -> str | None:
    """Resolve an open-access PDF URL from a reference's persisted URL, arXiv ID or raw citation."""
    if ref_item.open_access_pdf_url:
        return ref_item.open_access_pdf_url
    if ref_item.arxiv_id:
        return f"https://arxiv.org/pdf/{ref_item.arxiv_id}.pdf"
    if ref_item.raw_text:
        pdf_url, _ = resolve_open_access_pdf_url(ref_item.raw_text)
        return pdf_url
    return None


async def ensure_reference_has_public_pdf(
    db: AsyncSession,
    ref_item: ReferenceItemModel,
    resolver: IAcademicSearchResolverPort | None = None,
    user_id: UUID | None = None,
) -> str:
    """Ensure a reference item has a verifiable downloadable PDF or local PDF blob.

    Returns:
        Verified open access PDF URL or "__local__" sentinel when linked DocumentModel
        has file_size_bytes > 0.

    Raises:
        HTTPException(422, detail={"code": "REFERENCE_NO_PUBLIC_PDF", "message": "..."})
        when no public PDF is found or resolvable.
    """
    if ref_item.resolved_document_id:
        linked_doc = await db.get(DocumentModel, ref_item.resolved_document_id)
        if (
            linked_doc is not None
            and (user_id is None or linked_doc.user_id == user_id)
            and (linked_doc.file_size_bytes or 0) > 0
        ):
            return "__local__"

    if ref_item.open_access_pdf_url:
        return ref_item.open_access_pdf_url

    mutated = False
    candidate_url = resolve_reference_pdf_url(ref_item)
    if candidate_url:
        ref_item.open_access_pdf_url = candidate_url
        ref_item.access_status = "open_access_pdf"
        await db.commit()
        return candidate_url

    if ref_item.access_status in ("unverified", None) and resolver is not None:
        from core.domain.entities.reference import ExtractedReference, ParsedReferenceInfo

        extracted_ref = ExtractedReference(
            ref_index=ref_item.ref_index,
            raw_text=ref_item.raw_text or "",
            parsed=ParsedReferenceInfo(
                title=ref_item.parsed_title,
                authors=list(ref_item.parsed_authors or []),
                year=ref_item.parsed_year,
                arxiv_id=ref_item.arxiv_id,
                doi=ref_item.doi,
            ),
        )

        supports_force_refresh = False
        try:
            sig = inspect.signature(resolver.resolve_reference)
            supports_force_refresh = "force_refresh" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            )
        except (ValueError, TypeError):
            supports_force_refresh = False

        resolved = None
        try:
            if supports_force_refresh:
                resolved = await resolver.resolve_reference(extracted_ref, force_refresh=True)
            else:
                resolved = await resolver.resolve_reference(extracted_ref)
        except Exception as exc:
            logger.warning(
                "ensure_reference_resolve_failed",
                ref_index=ref_item.ref_index,
                error=str(exc),
            )

        if resolved:
            mutated = True
            ref_item.open_access_pdf_url = getattr(resolved, "open_access_pdf_url", None) or None
            ref_item.landing_url = getattr(resolved, "landing_url", None) or None
            ref_item.resolution_sources = getattr(resolved, "sources", None) or []
            ref_item.resolved_at = datetime.now(timezone.utc)

            resolved_status = getattr(resolved, "access_status", None)
            if isinstance(resolved_status, str) and resolved_status in (
                "open_access_pdf",
                "paywalled",
                "no_public_pdf",
                "unverified",
                "abstract_only",
            ):
                if resolved_status == "abstract_only":
                    ref_item.access_status = (
                        "paywalled" if (ref_item.doi or ref_item.landing_url) else "no_public_pdf"
                    )
                else:
                    ref_item.access_status = resolved_status
            elif ref_item.open_access_pdf_url:
                ref_item.access_status = "open_access_pdf"
            elif ref_item.doi or ref_item.landing_url:
                ref_item.access_status = "paywalled"
            else:
                ref_item.access_status = "no_public_pdf"

            if getattr(resolved, "doi", None) and not ref_item.doi:
                ref_item.doi = resolved.doi
            if getattr(resolved, "arxiv_id", None) and not ref_item.arxiv_id:
                ref_item.arxiv_id = resolved.arxiv_id
            if getattr(resolved, "year", None) and not ref_item.parsed_year:
                ref_item.parsed_year = resolved.year
            if getattr(resolved, "authors", None) and (
                not ref_item.parsed_authors or len(ref_item.parsed_authors) == 0
            ):
                ref_item.parsed_authors = resolved.authors
            res_title = getattr(resolved, "title", None)
            if res_title and res_title.strip() and not ref_item.parsed_title:
                ref_item.parsed_title = res_title.strip()

            await db.flush()

            if ref_item.open_access_pdf_url:
                await db.commit()
                return ref_item.open_access_pdf_url

            candidate_url = resolve_reference_pdf_url(ref_item)
            if candidate_url:
                ref_item.open_access_pdf_url = candidate_url
                ref_item.access_status = "open_access_pdf"
                await db.commit()
                return candidate_url

    if mutated:
        await db.commit()

    raise HTTPException(
        status_code=422,
        detail={
            "code": "REFERENCE_NO_PUBLIC_PDF",
            "message": (
                "Tài liệu tham khảo này không có bản PDF công khai "
                "nên không thể ingest vào phiên đọc hoặc lưu thư viện."
            ),
        },
    )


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
        parsed_metadata=(
            {
                **({"abstract": ref_item.raw_text} if ref_item.raw_text else {}),
                **({"arxiv_id": ref_item.arxiv_id} if ref_item.arxiv_id else {}),
            }
        ),
        is_persistent=is_persistent,
        is_starred=is_starred,
        starred_at=now if is_starred else None,
    )
    db.add(target_doc)
    await db.flush()
    ref_item.resolved_document_id = target_doc.id
    return target_doc, pdf_url, True


@dataclass
class PdfResolutionOutcome:
    """Result of attempting OA/Exa PDF resolution and CAS ingestion for a document."""

    resolved: bool
    should_parse: bool
    status: str
    access_status: str
    pdf_url: str | None = None
    message: str = ""


async def resolve_and_attach_pdf_for_document(
    *,
    session: AsyncSession,
    document_id: UUID,
    user_id: UUID,
    doc_service: DocumentService,
    pdf_url: str | None = None,
    raw_text: str | None = None,
    title: str | None = None,
    doi: str | None = None,
    arxiv_id: str | None = None,
    resolver: IAcademicSearchResolverPort | None = None,
) -> PdfResolutionOutcome | None:
    """Resolve an OA/Exa PDF URL, download into CAS storage, or transition to abstract_only."""
    from core.domain.entities.reference import ExtractedReference, ParsedReferenceInfo

    stmt = select(DocumentModel).where(
        DocumentModel.id == document_id,
        DocumentModel.user_id == user_id,
    )
    doc = (await session.execute(stmt)).scalar_one_or_none()
    if not doc:
        return None

    has_real_blob = (
        bool(doc.file_size_bytes and doc.file_size_bytes > 0)
        and bool(doc.content_hash)
        and not str(doc.content_hash).startswith(("cas_ref_", "abstract_only"))
    )
    if doc.status in ("ready", "completed") or (
        has_real_blob and doc.status in ("processing", "parsing")
    ):
        return PdfResolutionOutcome(
            resolved=True,
            should_parse=False,
            status=doc.status,
            access_status=doc.access_status,
            pdf_url=pdf_url,
            message="Tài liệu đã có bản PDF.",
        )

    existing_meta = dict(doc.parsed_metadata) if isinstance(doc.parsed_metadata, dict) else {}
    effective_arxiv_id = arxiv_id or existing_meta.get("arxiv_id")

    if not pdf_url:
        try:
            active_resolver = resolver
            if active_resolver is None:
                from api.deps import get_academic_resolver

                active_resolver = get_academic_resolver()

            landing_hint = existing_meta.get("landing_url")
            ref_raw = " ".join(
                part
                for part in [
                    raw_text or existing_meta.get("abstract") or doc.title or "",
                    landing_hint or "",
                ]
                if part
            ).strip()
            extracted_ref = ExtractedReference(
                ref_index=1,
                raw_text=ref_raw,
                parsed=ParsedReferenceInfo(
                    title=title or doc.title,
                    authors=list(doc.authors or []),
                    year=doc.publication_year,
                    doi=doi or doc.doi,
                    arxiv_id=effective_arxiv_id,
                ),
            )
            resolved = await active_resolver.resolve_reference(extracted_ref)
            if resolved:
                if resolved.open_access_pdf_url:
                    pdf_url = resolved.open_access_pdf_url
                if resolved.abstract:
                    existing_meta["abstract"] = resolved.abstract
                if resolved.arxiv_id and not existing_meta.get("arxiv_id"):
                    existing_meta["arxiv_id"] = resolved.arxiv_id
                if resolved.landing_url and not existing_meta.get("landing_url"):
                    existing_meta["landing_url"] = resolved.landing_url
                doc.parsed_metadata = existing_meta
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
                "resolve_and_attach_pdf_resolve_failed",
                document_id=str(document_id),
                error=str(exc),
            )

    candidate_pdf_urls: list[str] = []
    if pdf_url:
        candidate_pdf_urls.append(pdf_url)
    fallback_arxiv = existing_meta.get("arxiv_id") or effective_arxiv_id
    if fallback_arxiv:
        arxiv_pdf_url = f"https://arxiv.org/pdf/{fallback_arxiv}.pdf"
        if arxiv_pdf_url not in candidate_pdf_urls:
            candidate_pdf_urls.append(arxiv_pdf_url)

    for candidate_pdf in candidate_pdf_urls:
        res = await doc_service.ingest_pdf_from_url(candidate_pdf, db=session)
        if res:
            content_hash, file_size_bytes = res
            doc.content_hash = content_hash
            doc.file_size_bytes = file_size_bytes
            doc.status = "processing"
            doc.stage = "queued"
            doc.progress = 0
            doc.access_status = "open_access_pdf"
            await session.commit()
            return PdfResolutionOutcome(
                resolved=True,
                should_parse=True,
                status="processing",
                access_status="open_access_pdf",
                pdf_url=candidate_pdf,
                message="Đã tìm thấy và tải xuống bản PDF miễn phí. Hệ thống đang xử lý tài liệu.",
            )

    ref_stmt = select(ReferenceItemModel).where(
        ReferenceItemModel.resolved_document_id == document_id
    )
    ref_items = list((await session.execute(ref_stmt)).scalars().all())
    for r_item in ref_items:
        r_item.open_access_pdf_url = None
        has_publisher_link = bool(r_item.doi and r_item.doi.strip()) or bool(
            r_item.landing_url and r_item.landing_url.strip()
        )
        r_item.access_status = "paywalled" if has_publisher_link else "no_public_pdf"

    doc.status = "abstract_only"
    doc.access_status = "paywalled"
    await session.commit()
    return PdfResolutionOutcome(
        resolved=False,
        should_parse=False,
        status="abstract_only",
        access_status=doc.access_status,
        pdf_url=None,
        message=(
            "Không tìm thấy bản PDF Open Access miễn phí. Tài liệu hiện chỉ hiển thị thông tin "
            "tóm tắt; bạn có thể tải tệp PDF thủ công."
        ),
    )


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
    if db is not None:
        session_ctx = contextlib.nullcontext(db)
    else:
        from api.db.session import AsyncSessionLocal

        session_ctx = AsyncSessionLocal()

    async with session_ctx as session:
        outcome = await resolve_and_attach_pdf_for_document(
            session=session,
            document_id=document_id,
            user_id=user_id,
            doc_service=doc_service,
            pdf_url=pdf_url,
            raw_text=raw_text,
            title=title,
            doi=doi,
            arxiv_id=arxiv_id,
            resolver=resolver,
        )
        if outcome and outcome.resolved and outcome.should_parse:
            await doc_service.parse_document_background(document_id, user_id)
        elif outcome and not outcome.resolved:
            ref_stmt = select(ReferenceItemModel).where(
                ReferenceItemModel.resolved_document_id == document_id
            )
            ref_items = list((await session.execute(ref_stmt)).scalars().all())
            downgraded = False
            for r_item in ref_items:
                if (
                    r_item.open_access_pdf_url is not None
                    or r_item.access_status == "open_access_pdf"
                ):
                    r_item.open_access_pdf_url = None
                    has_publisher_link = bool(r_item.doi and r_item.doi.strip()) or bool(
                        r_item.landing_url and r_item.landing_url.strip()
                    )
                    r_item.access_status = "paywalled" if has_publisher_link else "no_public_pdf"
                    downgraded = True
            if downgraded:
                await session.commit()
