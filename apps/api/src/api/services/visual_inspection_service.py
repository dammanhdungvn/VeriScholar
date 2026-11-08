"""Visual Page Inspection Service for rendering PDF pages and resolving documents."""

import base64
import logging
from typing import Any
from uuid import UUID

import pymupdf
from api.core.config import resolve_openai_model

logger = logging.getLogger(__name__)

TEXT_ONLY_MODELS: frozenset[str] = frozenset(
    {
        "o3-mini",
        "o1-mini",
        "o1-preview",
        "o1",
    }
)


def supports_vision(model: str) -> bool:
    """Check if model supports image inputs in chat completions."""
    canonical = resolve_openai_model(model).lower()
    return canonical not in TEXT_ONLY_MODELS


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


async def execute_vision_extraction(
    openai_client: Any,
    image_data_url: str,
    model: str = "gpt-6-luna",
    focus: str | None = None,
    system_prompt: str | None = None,
) -> tuple[str, dict[str, int]]:
    """Execute focused multimodal vision extraction on a rendered page image.

    Args:
        openai_client: Async OpenAI client instance.
        image_data_url: Base64 data URL string (data:image/png;base64,...).
        model: Requested model name. If text-only (e.g. o3-mini), routes to gpt-6-luna.
        focus: Specific element or question to inspect (e.g. 'Table 2', 'Figure 1').
        system_prompt: Custom system prompt instructions.

    Returns:
        Tuple of (extracted_markdown_content, usage_tokens_dict).
    """
    vision_model = model if supports_vision(model) else "gpt-6-luna"

    sys_content = system_prompt or (
        "You are an expert scientific document visual analyst. "
        "Transcribe tables, figures, formulas, or diagrams on this page "
        "with 100% precision into clean GitHub-Flavored Markdown. "
        "Preserve all numbers, symbols, column alignments, and scientific "
        "notations exactly as shown."
    )
    user_text = focus or "Transcribe tables, figures, formulas on this page into clean Markdown."

    messages = [
        {
            "role": "system",
            "content": sys_content,
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": user_text,
                },
                {
                    "type": "image_url",
                    "image_url": {"url": image_data_url},
                },
            ],
        },
    ]

    response = await openai_client.chat.completions.create(
        model=vision_model,
        messages=messages,
    )

    content = ""
    if response and hasattr(response, "choices") and response.choices:
        choice = response.choices[0]
        msg = getattr(choice, "message", None)
        if msg and hasattr(msg, "content"):
            content = msg.content or ""

    usage_dict = {"prompt_tokens": 0, "completion_tokens": 0}
    if response and hasattr(response, "usage") and response.usage:
        usage = response.usage
        usage_dict["prompt_tokens"] = getattr(usage, "prompt_tokens", 0) or 0
        usage_dict["completion_tokens"] = getattr(usage, "completion_tokens", 0) or 0

    return content, usage_dict
