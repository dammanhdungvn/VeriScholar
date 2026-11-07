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
            assert "Bài báo đề xuất khung đánh giá Ragas." in raw_text
