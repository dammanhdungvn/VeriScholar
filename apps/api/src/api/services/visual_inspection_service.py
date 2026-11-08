"""Visual Page Inspection Service for rendering PDF pages and resolving documents."""

import base64
import logging
from typing import Any
from uuid import UUID

import pymupdf

logger = logging.getLogger(__name__)


def render_pdf_page_to_png_base64(pdf_bytes: bytes, page_number: int, dpi: int = 150) -> str:
    """Render a specific PDF page to a base64-encoded PNG data URL using PyMuPDF.

    Args:
        pdf_bytes: Raw bytes of the PDF document.
        page_number: 1-based page number to render.
        dpi: Resolution in dots per inch (default 150).

    Returns:
        Data URL string in format 'data:image/png;base64,...'.

    Raises:
        ValueError: If page_number is out of bounds (< 1 or > len(doc)).
    """
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        total_pages = len(doc)
        if page_number < 1 or page_number > total_pages:
            raise ValueError(
                f"Trang {page_number} không tồn tại trong tài liệu (tổng {total_pages} trang)"
            )
        page = doc[page_number - 1]
        pix = page.get_pixmap(dpi=dpi)
        png_bytes = pix.tobytes("png")
        b64_str = base64.b64encode(png_bytes).decode("utf-8")
        return f"data:image/png;base64,{b64_str}"
    finally:
        doc.close()


def _get_doc_field(doc: Any, field_name: str) -> Any:
    """Safely extract field from object attribute or dict key."""
    if isinstance(doc, dict):
        return doc.get(field_name)
    return getattr(doc, field_name, None)


def resolve_session_document(
    document_id_or_title: str | None,
    session_documents: list[Any],
    default_document: Any | None = None,
) -> Any | None:
    """Resolve a target document from session documents by UUID, title, or filename.

    Args:
        document_id_or_title: Document UUID string, title, or filename (optional).
        session_documents: List of candidate document objects attached to the session.
        default_document: Fallback document to return if query is omitted or unmatched.

    Returns:
        The matched document object, or default_document / single session document if available.
    """
    if not session_documents:
        return default_document

    query = (document_id_or_title or "").strip()

    if query:
        # 1. Attempt UUID parsing and exact match
        try:
            target_uuid = UUID(query)
            for doc in session_documents:
                doc_id = _get_doc_field(doc, "id")
                if doc_id is not None:
                    if isinstance(doc_id, UUID) and doc_id == target_uuid:
                        return doc
                    if str(doc_id).lower() == str(target_uuid).lower():
                        return doc
        except (ValueError, TypeError, AttributeError):
            pass

        # Direct string ID match if doc.id is not a standard UUID
        for doc in session_documents:
            doc_id = _get_doc_field(doc, "id")
            if doc_id is not None and str(doc_id).lower() == query.lower():
                return doc

        query_lower = query.lower()

        # 2. Case-insensitive exact match against title or filename
        for doc in session_documents:
            title = _get_doc_field(doc, "title")
            if title and str(title).lower() == query_lower:
                return doc
            filename = _get_doc_field(doc, "filename")
            if filename and str(filename).lower() == query_lower:
                return doc

        # 3. Case-insensitive substring match against title or filename
        for doc in session_documents:
            title = _get_doc_field(doc, "title")
            if title and (query_lower in str(title).lower() or str(title).lower() in query_lower):
                return doc
            filename = _get_doc_field(doc, "filename")
            if filename and (
                query_lower in str(filename).lower() or str(filename).lower() in query_lower
            ):
                return doc

    # Fallback if omitted or unmatched
    if default_document is not None:
        return default_document

    if len(session_documents) == 1:
        return session_documents[0]

    return None
