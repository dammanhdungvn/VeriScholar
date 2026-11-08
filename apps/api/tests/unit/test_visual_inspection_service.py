from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from api.services.visual_inspection_service import (
    render_pdf_page_to_png_base64,
    resolve_session_document,
)


def test_render_pdf_page_to_png_base64_renders_valid_png():
    with open("data/papers/Attention Is All You Need.pdf", "rb") as f:
        pdf_bytes = f.read()
    data_url = render_pdf_page_to_png_base64(pdf_bytes, page_number=8, dpi=150)
    assert data_url.startswith("data:image/png;base64,")
    assert len(data_url) > 1000


def test_render_pdf_page_to_png_base64_out_of_bounds():
    with open("data/papers/Attention Is All You Need.pdf", "rb") as f:
        pdf_bytes = f.read()

    with pytest.raises(ValueError, match="Trang 0 không tồn tại"):
        render_pdf_page_to_png_base64(pdf_bytes, page_number=0)

    with pytest.raises(ValueError, match="Trang 999 không tồn tại"):
        render_pdf_page_to_png_base64(pdf_bytes, page_number=999)


def test_resolve_session_document_by_uuid_and_title():
    doc1_id = uuid4()
    doc1 = MagicMock(id=doc1_id, title="Attention Is All You Need", filename="attention.pdf")
    doc2_id = uuid4()
    doc2 = MagicMock(id=doc2_id, title="Deep Residual Learning", filename="resnet.pdf")
    docs = [doc1, doc2]

    # Match by exact UUID
    assert resolve_session_document(str(doc1_id), docs) == doc1
    # Match by partial / case-insensitive title
    assert resolve_session_document("attention is all you need", docs) == doc1
    assert resolve_session_document("resnet.pdf", docs) == doc2
    # Fallback to default
    assert resolve_session_document(None, docs, default_document=doc1) == doc1


def test_resolve_session_document_fallback_single_doc():
    doc1 = MagicMock(id=uuid4(), title="Attention", filename="attention.pdf")
    # Single doc fallback when no query and no default provided
    assert resolve_session_document(None, [doc1]) == doc1
    # Single doc fallback when query does not match and no default provided
    assert resolve_session_document("non-existent-query", [doc1]) == doc1
    # Multiple docs fallback when query does not match and no default provided
    assert resolve_session_document("non-existent-query", [doc1, MagicMock(id=uuid4())]) is None
