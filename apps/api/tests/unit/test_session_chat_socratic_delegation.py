from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from api.schemas.session_chat import SessionChatMessageRequest
from api.services.session_chat_service import SessionChatService


@pytest.mark.asyncio
async def test_session_chat_service_delegates_to_socratic_agent_without_raw_chunk_dump():
    # Verify that stream_chat yields clean agent events and never produces raw chunk fallback headers
    mock_db = MagicMock()
    service = SessionChatService(db=mock_db)

    with patch.object(service, "_resolve_active_model_and_client") as mock_resolve:
        mock_client = MagicMock()
        mock_resolve.return_value = ("gpt-6-luna", mock_client)
        with patch("api.agents.socratic_agent.SocraticAgent.execute_turn") as mock_agent_turn:

            async def fake_events(*args, **kwargs):
                yield {"type": "reasoning", "content": "Đang phân tích câu hỏi..."}
                yield {"type": "token", "content": "Bài báo đề xuất khung đánh giá Ragas."}

            mock_agent_turn.side_effect = fake_events

            req = SessionChatMessageRequest(content="Hãy tóm tắt bài báo này")
            events = []
            async for sse_raw in service.stream_chat(
                session_id=uuid4(),
                user_id=uuid4(),
                request=req,
                is_disconnected=AsyncMock(return_value=False),
            ):
                events.append(sse_raw)

            # Must not contain raw dump header
            raw_text = "".join(events)
            assert "Dựa trên đối chiếu" not in raw_text
            assert "tổng hợp trực tiếp từ các phân đoạn nguồn" not in raw_text
            assert "Theo ghi nhận tại Trang" not in raw_text
            assert "Bài báo đề xuất khung đánh giá Ragas." in raw_text


@pytest.mark.asyncio
async def test_session_chat_service_handles_pydantic_completion_usage_object():
    """Verify that stream_chat safely handles non-dict completion usage objects."""
    import json

    mock_db = MagicMock()
    service = SessionChatService(db=mock_db)

    class MockPydanticUsage:
        prompt_tokens = 210
        completion_tokens = 75
        total_tokens = 285
        completion_tokens_details = MagicMock(reasoning_tokens=30)

    with patch.object(service, "_resolve_active_model_and_client") as mock_resolve:
        mock_client = MagicMock()
        mock_resolve.return_value = ("gpt-6-luna", mock_client)
        with patch("api.agents.socratic_agent.SocraticAgent.execute_turn") as mock_agent_turn:

            async def fake_events(*args, **kwargs):
                yield {"type": "token", "content": "Kết quả thực nghiệm."}
                yield {"type": "done", "usage": MockPydanticUsage(), "full_content": "Kết quả."}

            mock_agent_turn.side_effect = fake_events

            req = SessionChatMessageRequest(content="Phân tích kết quả")
            events = []
            async for sse_raw in service.stream_chat(
                session_id=uuid4(),
                user_id=uuid4(),
                request=req,
                is_disconnected=AsyncMock(return_value=False),
            ):
                events.append(sse_raw)

            done_events = [
                json.loads(line[6:])
                for raw in events
                for line in raw.splitlines()
                if line.startswith("data: ") and line != "data: [DONE]"
            ]
            done_payload = next(d for d in done_events if d.get("type") == "done")
            assert done_payload["prompt_tokens"] == 210
            assert done_payload["completion_tokens"] == 75
            assert done_payload["total_tokens"] == 285


@pytest.mark.asyncio
async def test_resolve_active_model_and_client_instantiates_async_openai():
    from openai import AsyncOpenAI

    service = SessionChatService(db=MagicMock())
    model, client = await service._resolve_active_model_and_client(
        user_id=uuid4(), requested_model="gpt-6-luna"
    )
    assert isinstance(client, AsyncOpenAI)
    assert hasattr(client, "responses")
    assert hasattr(client, "chat")


@pytest.mark.asyncio
async def test_session_chat_service_injects_inspect_page_visual_into_socratic_agent():
    mock_db = MagicMock()
    service = SessionChatService(db=mock_db)

    captured_agent_init = {}

    def mock_agent_init(self, *args, **kwargs):
        captured_agent_init.update(kwargs)

    with (
        patch.object(service, "_resolve_active_model_and_client") as mock_resolve,
        patch(
            "api.agents.socratic_agent.SocraticAgent.__init__",
            side_effect=mock_agent_init,
            autospec=True,
        ),
        patch("api.agents.socratic_agent.SocraticAgent.execute_turn") as mock_execute,
    ):
        mock_resolve.return_value = ("gpt-6-luna", MagicMock())

        async def fake_events(*args, **kwargs):
            yield {"type": "token", "content": "Done"}

        mock_execute.side_effect = fake_events

        req = SessionChatMessageRequest(content="Bảng 2 nói gì?")
        async for _ in service.stream_chat(
            session_id=uuid4(),
            user_id=uuid4(),
            request=req,
            is_disconnected=AsyncMock(return_value=False),
        ):
            pass

        assert "inspect_page_visual_fn" in captured_agent_init
        assert callable(captured_agent_init["inspect_page_visual_fn"])


@pytest.mark.asyncio
async def test_inspect_page_visual_for_agent_executes_end_to_end():
    mock_db = MagicMock()
    service = SessionChatService(db=mock_db)

    with open("data/papers/Attention Is All You Need.pdf", "rb") as f:
        pdf_bytes = f.read()

    doc_id = uuid4()
    doc = MagicMock()
    doc.id = doc_id
    doc.title = "Attention Is All You Need"
    doc.filename = "attention.pdf"
    doc.content_bytes = pdf_bytes

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.choices = [
        MagicMock(message=MagicMock(content="| Model | BLEU |\n| Transformer | 28.4 |"))
    ]
    mock_resp.usage = MagicMock(prompt_tokens=1500, completion_tokens=80)
    mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

    markdown, usage, meta = await service._inspect_page_visual_for_agent(
        active_documents=[doc],
        client=mock_client,
        resolved_model="gpt-6-luna",
        document_id=str(doc_id),
        page_number=8,
        focus="Table 2: BLEU scores",
    )

    assert "| Transformer | 28.4 |" in markdown
    assert usage["prompt_tokens"] == 1500
    assert usage["completion_tokens"] == 80
    assert meta["page_number"] == 8
    assert meta["document_id"] == str(doc_id)
    assert meta["title"] == "Attention Is All You Need"


@pytest.mark.asyncio
async def test_inspect_page_visual_for_agent_handles_unresolved_document():
    mock_db = MagicMock()
    service = SessionChatService(db=mock_db)

    markdown, usage, meta = await service._inspect_page_visual_for_agent(
        active_documents=[],
        client=MagicMock(),
        resolved_model="gpt-6-luna",
        document_id="unknown-doc",
        page_number=1,
    )
    assert "Tài liệu không xác định" in markdown
    assert usage == {"prompt_tokens": 0, "completion_tokens": 0}
    assert meta == {}


@pytest.mark.asyncio
async def test_inspect_page_visual_for_agent_handles_missing_pdf_bytes():
    mock_db = MagicMock()
    service = SessionChatService(db=mock_db)

    doc = MagicMock()
    doc.id = uuid4()
    doc.title = "No File Doc"
    doc.filename = "nofile.pdf"
    doc.content_bytes = None
    doc.content_hash = "non_existent_hash"
    doc.storage_path = "/non/existent/path.pdf"

    mock_storage = MagicMock()
    mock_storage.blob_exists = AsyncMock(return_value=False)
    service.storage = mock_storage

    markdown, usage, meta = await service._inspect_page_visual_for_agent(
        active_documents=[doc],
        client=MagicMock(),
        resolved_model="gpt-6-luna",
        document_id=str(doc.id),
        page_number=1,
    )
    assert "Không tìm thấy tệp PDF vật lý" in markdown
    assert usage == {"prompt_tokens": 0, "completion_tokens": 0}
    assert meta["page_number"] == 1


def test_build_socratic_system_prompt_includes_visual_inspection_rule():
    prompt = SessionChatService._build_socratic_system_prompt()
    assert "inspect_paper_page_visual" in prompt
    assert "Kiểm tra trực quan" in prompt
