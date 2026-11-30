"""TDD regression tests for real neural translation fallback when OpenAI returns 429."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from api.db.models.session import ResearchSessionModel
from api.db.models.user import UserModel
from api.schemas.session import SessionTranslateRequest
from api.services.session_service import SessionService
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_translate_selection_uses_free_neural_fallback_on_openai_429(
    db_session: AsyncSession,
) -> None:
    """When OpenAI raises 429 insufficient_quota, translate_selection must invoke the free
    neural translation fallback so full English sentences do not remain untranslated."""
    user = UserModel(
        id=uuid4(),
        email=f"trans-429-{uuid4().hex[:8]}@verischolar.test",
        hashed_password="x",
        full_name="Translator",
        is_verified=True,
    )
    db_session.add(user)
    await db_session.flush()

    sess = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        workspace_type="reading",
        title="Translation Fallback Session",
    )
    db_session.add(sess)
    await db_session.flush()

    quota_client = MagicMock()
    quota_client.responses = MagicMock()
    quota_client.responses.create = AsyncMock(
        side_effect=RuntimeError("Error code: 429 - You have no credits remaining.")
    )

    svc = SessionService(db=db_session)
    req = SessionTranslateRequest(
        text=(
            "Equal contribution. Listing order is random. Jakob proposed replacing RNNs "
            "with self-attention and started the effort to evaluate this idea."
        ),
        target_language="Vietnamese",
    )

    mock_http_resp = MagicMock()
    mock_http_resp.status_code = 200
    mock_http_resp.raise_for_status = MagicMock()
    mock_http_resp.json = MagicMock(
        return_value=[
            [
                "Đóng góp ngang nhau. Thứ tự liệt kê là ngẫu nhiên. Jakob đề xuất thay thế "
                "RNN bằng cơ chế tự chú ý và bắt đầu nỗ lực đánh giá ý tưởng này.",
                "en",
            ]
        ]
    )

    mock_async_http = AsyncMock()
    mock_async_http.__aenter__.return_value = mock_async_http
    mock_async_http.post = AsyncMock(return_value=mock_http_resp)
    mock_async_http.get = AsyncMock(return_value=mock_http_resp)

    with patch("httpx.AsyncClient", return_value=mock_async_http):
        res = await svc.translate_selection(
            session_id=sess.id,
            user_id=user.id,
            payload=req,
            openai_client=quota_client,
        )

    assert "Đóng góp ngang nhau" in res.translated_text
    assert "Equal contribution. Listing order is random." not in res.translated_text
    assert "self-attention" in res.translated_text.lower()
