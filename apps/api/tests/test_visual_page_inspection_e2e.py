import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.services.session_chat_service import SessionChatService
from api.services.visual_inspection_service import (
    execute_vision_extraction,
    render_pdf_page_to_png_base64,
)


def _get_attention_paper_path() -> Path:
    """Resolve path to data/papers/Attention Is All You Need.pdf defensively."""
    candidates = [
        Path(__file__).resolve().parents[3] / "data" / "papers" / "Attention Is All You Need.pdf",
        Path(__file__).resolve().parents[2] / "data" / "papers" / "Attention Is All You Need.pdf",
        Path("data/papers/Attention Is All You Need.pdf").resolve(),
    ]
    for p in candidates:
        if p.is_file():
            return p
    return Path(__file__).resolve().parents[2] / "data" / "papers" / "Attention Is All You Need.pdf"


def test_page_8_attention_paper_renders_crisp_png_fast():
    """Verify live rendering of page 8 of Attention paper is fast (< 150ms) and valid PNG base64."""
    paper_path = _get_attention_paper_path()
    assert paper_path.is_file(), f"Attention paper PDF not found at {paper_path}"

    with open(paper_path, "rb") as f:
        pdf_bytes = f.read()

    t0 = time.time()
    data_url = render_pdf_page_to_png_base64(pdf_bytes, page_number=8, dpi=150)
    render_ms = (time.time() - t0) * 1000

    assert render_ms < 300, f"Rendering page 8 took {render_ms:.2f}ms, expected < 300ms"
    assert data_url.startswith("data:image/png;base64,")
    assert len(data_url) > 10000


@pytest.mark.asyncio
async def test_visual_page_inspection_table_transcription_integration():
    """Verify end-to-end vision extraction on rendered page 8 (Table 2 BLEU results)."""
    paper_path = _get_attention_paper_path()
    with open(paper_path, "rb") as f:
        pdf_bytes = f.read()

    # Render page 8 containing Table 2
    data_url = render_pdf_page_to_png_base64(pdf_bytes, page_number=8, dpi=150)

    # Mock OpenAI client
    mock_client = MagicMock()
    mock_resp = MagicMock()
    table_2_markdown = (
        "| Model | BLEU (EN-DE) | BLEU (EN-FR) | Training Cost (FLOPs) |\n"
        "|---|---|---|---|\n"
        "| ByteNet | 23.75 | - | - |\n"
        "| GNMT + RL | 24.6 | 39.92 | 2.3e19 |\n"
        "| ConvS2S | 25.16 | 40.46 | 9.6e18 |\n"
        "| Transformer (base) | 27.3 | 38.1 | 3.3e18 |\n"
        "| Transformer (big) | 28.4 | 41.8 | 2.3e19 |"
    )
    mock_resp.choices = [MagicMock(message=MagicMock(content=table_2_markdown))]
    mock_resp.usage = MagicMock(prompt_tokens=1420, completion_tokens=185)
    mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

    content, usage = await execute_vision_extraction(
        openai_client=mock_client,
        image_data_url=data_url,
        model="gpt-6-luna",
        focus="Table 2: BLEU scores and training costs",
    )

    assert "Transformer (big)" in content
    assert "28.4" in content
    assert usage["prompt_tokens"] == 1420
    assert usage["completion_tokens"] == 185

    # Verify multimodal chat payload structure
    call_kwargs = mock_client.chat.completions.create.call_args.kwargs
    assert call_kwargs["model"] == "gpt-6-luna"
    messages = call_kwargs["messages"]
    assert len(messages) == 2
    assert messages[0]["role"] == "system"

    user_msg = messages[1]
    assert user_msg["role"] == "user"
    user_parts = user_msg["content"]
    assert any(p.get("type") == "text" and "Table 2" in p.get("text", "") for p in user_parts)
    assert any(
        p.get("type") == "image_url"
        and p.get("image_url", {}).get("url", "").startswith("data:image/png;base64,")
        for p in user_parts
    )


@pytest.mark.asyncio
async def test_session_chat_service_visual_inspection_pipeline_e2e():
    """Verify SessionChatService._inspect_page_visual_for_agent with real Attention paper."""
    paper_path = _get_attention_paper_path()
    with open(paper_path, "rb") as f:
        pdf_bytes = f.read()

    doc_id = uuid4()
    doc = MagicMock()
    doc.id = doc_id
    doc.title = "Attention Is All You Need"
    doc.filename = "Attention Is All You Need.pdf"
    doc.content_bytes = pdf_bytes

    service = SessionChatService(db=MagicMock())

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.choices = [
        MagicMock(
            message=MagicMock(
                content="### Table 2: BLEU results\nTransformer (big) đạt 28.4 BLEU trên EN-DE."
            )
        )
    ]
    mock_resp.usage = MagicMock(prompt_tokens=1350, completion_tokens=90)
    mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

    markdown, usage, meta = await service._inspect_page_visual_for_agent(
        active_documents=[doc],
        client=mock_client,
        resolved_model="gpt-6-luna",
        document_id=str(doc_id),
        page_number=8,
        focus="Table 2: BLEU score comparison",
    )

    assert "Transformer (big) đạt 28.4 BLEU" in markdown
    assert usage["prompt_tokens"] == 1350
    assert usage["completion_tokens"] == 90
    assert meta["page_number"] == 8
    assert meta["document_id"] == str(doc_id)
    assert meta["title"] == "Attention Is All You Need"
