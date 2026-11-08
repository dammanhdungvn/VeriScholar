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

