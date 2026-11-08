from unittest.mock import AsyncMock, MagicMock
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


@pytest.mark.asyncio
async def test_execute_vision_extraction_routes_and_transcribes():
    from api.services.visual_inspection_service import execute_vision_extraction

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.choices = [
        MagicMock(
            message=MagicMock(content="| Model | BLEU |\n|---|---|\n| Transformer (big) | 28.4 |")
        )
    ]
    mock_resp.usage = MagicMock(prompt_tokens=1200, completion_tokens=150)
    mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

    content, usage = await execute_vision_extraction(
        openai_client=mock_client,
        image_data_url="data:image/png;base64,dummy",
        model="gpt-6-luna",
        focus="Table 2",
    )
    assert "Transformer (big)" in content
    assert usage["prompt_tokens"] == 1200
    assert usage["completion_tokens"] == 150
    # Verify vision model call payload includes image_url
    call_args = mock_client.chat.completions.create.call_args.kwargs
    messages = call_args["messages"]
    assert any("image_url" in str(m) for m in messages)


@pytest.mark.asyncio
async def test_execute_vision_extraction_routes_text_only_model_to_gpt6_luna():
    from api.services.visual_inspection_service import execute_vision_extraction

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.choices = [MagicMock(message=MagicMock(content="Figure 1 extracted"))]
    mock_resp.usage = MagicMock(prompt_tokens=800, completion_tokens=100)
    mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

    content, usage = await execute_vision_extraction(
        openai_client=mock_client,
        image_data_url="data:image/png;base64,dummy",
        model="o3-mini",
        focus="Figure 1",
    )
    assert content == "Figure 1 extracted"
    call_args = mock_client.chat.completions.create.call_args.kwargs
    assert call_args["model"] == "gpt-6-luna"
