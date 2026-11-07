"""Unit tests for OpenAI flagship model normalization and connection dispatching."""

import pytest
from api.core.config import (
    VALID_OPENAI_MODELS,
    get_openai_dispatch_params,
    is_dual_mode_model,
    is_reasoning_first_model,
    resolve_openai_model,
    settings,
)


def test_flagship_models_registered_and_luna_is_default():
    # 4 Flagship models must be registered
    assert "gpt-6-luna" in VALID_OPENAI_MODELS
    assert "gpt-6.1-terra" in VALID_OPENAI_MODELS
    assert "gpt-6.1-sol" in VALID_OPENAI_MODELS
    assert "gpt-6-astra" in VALID_OPENAI_MODELS

    # Default fallback
    assert resolve_openai_model(None) == "gpt-6-luna"
    assert resolve_openai_model("") == "gpt-6-luna"
    assert resolve_openai_model("unknown-model") == "gpt-6-luna"

    # Alias matching
    assert resolve_openai_model("luna") == "gpt-6-luna"
    assert resolve_openai_model("terra") == "gpt-6.1-terra"
    assert resolve_openai_model("sol") == "gpt-6.1-sol"
    assert resolve_openai_model("astra") == "gpt-6-astra"


def test_flagship_models_case_and_whitespace_insensitivity():
    assert resolve_openai_model("  LUNA  ") == "gpt-6-luna"
    assert resolve_openai_model("Terra") == "gpt-6.1-terra"
    assert resolve_openai_model("SOL") == "gpt-6.1-sol"
    assert resolve_openai_model(" Astra ") == "gpt-6-astra"
    assert resolve_openai_model("GPT-6-LUNA") == "gpt-6-luna"


def test_settings_default_openai_model_is_luna():
    assert settings.OPENAI_MODEL == "gpt-6-luna"


def test_model_aware_classification_and_dispatch():
    # Reasoning-first models: astra & sol (and o1/o3)
    assert is_reasoning_first_model("gpt-6-astra") is True
    assert is_reasoning_first_model("gpt-6.1-sol") is True
    assert is_reasoning_first_model("gpt-6-luna") is False

    # Dual-mode models: luna & terra
    assert is_dual_mode_model("gpt-6-luna") is True
    assert is_dual_mode_model("gpt-6.1-terra") is True
    assert is_dual_mode_model("gpt-6-astra") is False

    # Dispatch: Reasoning-first model always omits temperature and sends reasoning_effort
    params_astra = get_openai_dispatch_params("gpt-6-astra", reasoning_effort="high")
    assert "temperature" not in params_astra
    assert params_astra.get("reasoning_effort") == "high"

    # Dispatch: Reasoning-first model with 'off' or 'none' falls back to 'medium' reasoning
    params_astra_off = get_openai_dispatch_params("gpt-6-astra", reasoning_effort="off")
    assert "temperature" not in params_astra_off
    assert params_astra_off.get("reasoning_effort") == "medium"

    # Dispatch: Dual-mode model with reasoning active sends reasoning_effort and omits temperature
    params_luna_reasoning = get_openai_dispatch_params("gpt-6-luna", reasoning_effort="medium")
    assert "temperature" not in params_luna_reasoning
    assert params_luna_reasoning.get("reasoning_effort") == "medium"

    # Dispatch: Dual-mode model with reasoning disabled ('off' / 'none') sends temperature 1.0 and omits reasoning_effort
    params_luna_off = get_openai_dispatch_params("gpt-6-luna", reasoning_effort="off")
    assert "reasoning_effort" not in params_luna_off
    assert params_luna_off.get("temperature") == 1.0

    # Dispatch: Legacy model (gpt-4o) sends temperature and omits reasoning_effort
    params_4o = get_openai_dispatch_params("gpt-4o", reasoning_effort="high")
    assert "reasoning_effort" not in params_4o
    assert params_4o.get("temperature") == 0.3


def test_get_openai_dispatch_params_defensively_resolves_aliases():
    """Verify that alias strings passed directly to get_openai_dispatch_params are resolved."""
    # Luna alias
    luna_high = get_openai_dispatch_params("luna", reasoning_effort="high")
    assert luna_high.get("reasoning_effort") == "high"
    assert "temperature" not in luna_high

    luna_off = get_openai_dispatch_params("luna", reasoning_effort="off")
    assert luna_off.get("temperature") == 1.0
    assert "reasoning_effort" not in luna_off

    # Astra alias
    astra_params = get_openai_dispatch_params("astra")
    assert astra_params.get("reasoning_effort") == "medium"
    assert "temperature" not in astra_params

    # Terra alias
    terra_params = get_openai_dispatch_params("terra", reasoning_effort="low")
    assert terra_params.get("reasoning_effort") == "low"
    assert "temperature" not in terra_params

    # Sol alias
    sol_params = get_openai_dispatch_params("sol", reasoning_effort="high")
    assert sol_params.get("reasoning_effort") == "high"
    assert "temperature" not in sol_params


@pytest.mark.asyncio
async def test_valid_openai_completion_mock_response():
    """Verify that a valid OpenAI completion mock response synthesizes cleanly in GraphRagService."""
    from unittest.mock import AsyncMock, MagicMock

    from api.services.graph_rag_service import GraphRagService

    mock_client = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = (
        "Đồ thị tri thức cho thấy Attention Mechanism cải thiện hiệu năng 15%."
    )
    mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(choices=[mock_choice]))

    service = GraphRagService(openai_client=mock_client)
    answer, trace = await service._synthesize_answer(
        query="Attention mechanism hiệu quả ra sao?",
        mode="global",
        summaries=[],
        nodes=[{"name": "Attention", "type": "concept"}],
        edges=[],
        evidence=[{"page_number": 3, "chunk_text": "Attention improves performance by 15%."}],
        model="gpt-6-luna",
    )

    assert "Attention Mechanism cải thiện hiệu năng 15%" in answer
    mock_client.chat.completions.create.assert_awaited_once()


@pytest.mark.asyncio
async def test_session_chat_handles_401_authentication_error_with_user_alert():
    """Verify that HTTP 401 / AuthenticationError during session chat streaming yields user diagnostic message."""
    from unittest.mock import AsyncMock, MagicMock, patch
    from uuid import uuid4

    from api.schemas.session import SessionChatMessageRequest
    from api.services.session_chat_service import SessionChatService

    session_id = uuid4()
    user_id = uuid4()
    session_mock = MagicMock()
    session_mock.id = session_id
    session_mock.user_id = user_id
    session_mock.is_archived = False

    db_mock = AsyncMock()
    mock_res = MagicMock()
    mock_res.scalar_one_or_none.return_value = session_mock
    mock_res.scalars.return_value.all.return_value = []
    db_mock.execute.return_value = mock_res

    service = SessionChatService(db=db_mock)
    service._resolve_effective_openai_credentials = AsyncMock(
        return_value=("sk-invalid-expired-key", "gpt-6-luna", "https://api.openai.com/v1")
    )
    service.retrieve_and_prepare_context = AsyncMock(
        return_value=(
            [{"chunk_id": "c1", "content": "Sample content", "page_number": 1}],
            [],
            False,
        )
    )

    request = SessionChatMessageRequest(
        question="Tóm tắt nghiên cứu này?",
        scope="multi_paper",
    )
    is_disconnected = AsyncMock(return_value=False)

    # Simulate an authentication failure (HTTP 401) during stream dispatch
    with patch(
        "openai.resources.chat.completions.AsyncCompletions.create",
        side_effect=Exception("Error code: 401 - Unauthorized: Incorrect API key provided"),
    ):
        events: list[str] = []
        async for chunk in service.stream_chat(
            session_id=session_id,
            user_id=user_id,
            request=request,
            is_disconnected=is_disconnected,
        ):
            events.append(chunk)

    joined_stream = "".join(events)
    expected_msg = (
        "⚠️ Lỗi xác thực mô hình: API Key không hợp lệ hoặc đã hết hạn "
        "(HTTP 401 Unauthorized). Vui lòng kiểm tra cấu hình OPENAI_API_KEY trong file .env."
    )
    assert expected_msg in joined_stream


@pytest.mark.asyncio
async def test_session_chat_handles_httpx_401_status_code_with_user_alert():
    """Verify that HTTP 401 status returned via httpx stream yields user diagnostic message."""
    from unittest.mock import AsyncMock, MagicMock, patch
    from uuid import uuid4

    from api.schemas.session import SessionChatMessageRequest
    from api.services.session_chat_service import SessionChatService

    session_id = uuid4()
    user_id = uuid4()
    session_mock = MagicMock()
    session_mock.id = session_id
    session_mock.user_id = user_id
    session_mock.is_archived = False

    db_mock = AsyncMock()
    mock_res = MagicMock()
    mock_res.scalar_one_or_none.return_value = session_mock
    mock_res.scalars.return_value.all.return_value = []
    db_mock.execute.return_value = mock_res

    service = SessionChatService(db=db_mock)
    service._resolve_effective_openai_credentials = AsyncMock(
        return_value=("sk-invalid-expired-key", "gpt-6-luna", "https://api.openai.com/v1")
    )
    service.retrieve_and_prepare_context = AsyncMock(
        return_value=(
            [{"chunk_id": "c1", "content": "Sample content", "page_number": 1}],
            [],
            False,
        )
    )

    request = SessionChatMessageRequest(
        question="Tóm tắt nghiên cứu này?",
        scope="multi_paper",
    )
    is_disconnected = AsyncMock(return_value=False)

    class Mock401Response:
        def __init__(self) -> None:
            self.status_code = 401

        async def aiter_lines(self):
            if False:
                yield ""

        async def aread(self) -> bytes:
            return b'{"error": {"message": "Invalid API Key", "type": "invalid_request_error", "code": "invalid_api_key"}}'

    class MockAsyncClient401:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return False

        def stream(self, method, url, **kwargs):
            class StreamCtx:
                async def __aenter__(self_ctx):
                    return Mock401Response()

                async def __aexit__(self_ctx, exc_type, exc_val, exc_tb):
                    return False

            return StreamCtx()

    with patch("httpx.AsyncClient", MockAsyncClient401):
        events: list[str] = []
        async for chunk in service.stream_chat(
            session_id=session_id,
            user_id=user_id,
            request=request,
            is_disconnected=is_disconnected,
        ):
            events.append(chunk)

    joined_stream = "".join(events)
    expected_msg = (
        "⚠️ Lỗi xác thực mô hình: API Key không hợp lệ hoặc đã hết hạn "
        "(HTTP 401 Unauthorized). Vui lòng kiểm tra cấu hình OPENAI_API_KEY trong file .env."
    )
    assert expected_msg in joined_stream


@pytest.mark.asyncio
async def test_graph_rag_service_raises_http_401_on_authentication_error():
    """Verify that HTTP 401 / AuthenticationError in GraphRagService raises structured HTTPException 401."""
    from unittest.mock import AsyncMock, MagicMock

    import openai
    from api.services.graph_rag_service import GraphRagService
    from fastapi import HTTPException

    mock_client = MagicMock()
    mock_client.chat.completions.create = AsyncMock(
        side_effect=openai.AuthenticationError(
            message="Incorrect API key provided: sk-invalid",
            response=MagicMock(status_code=401),
            body={"error": {"message": "Incorrect API key", "code": "invalid_api_key"}},
        )
    )

    service = GraphRagService(openai_client=mock_client)

    with pytest.raises(HTTPException) as exc_info:
        await service._synthesize_answer(
            query="Kiến trúc mạng nơ-ron?",
            mode="global",
            summaries=[],
            nodes=[],
            edges=[],
            evidence=[],
            model="gpt-6-luna",
        )

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail.get("code") == "OPENAI_AUTH_FAILED"
    assert "API Key không hợp lệ hoặc hết hạn" in exc_info.value.detail.get("message", "")


@pytest.mark.asyncio
async def test_latex_coauthor_agent_handles_401_authentication_error():
    """Verify that HTTP 401 in LatexCoauthorAgent yields diagnostic error event."""
    from unittest.mock import AsyncMock, MagicMock

    import openai
    from api.agents.latex_agent import reason_and_plan

    mock_client = MagicMock()
    mock_client.chat = MagicMock()
    mock_client.chat.completions = MagicMock()
    mock_client.chat.completions.create = AsyncMock(
        side_effect=openai.AuthenticationError(
            message="Incorrect API key provided: sk-invalid",
            response=MagicMock(status_code=401),
            body={"error": {"message": "Incorrect API key", "code": "invalid_api_key"}},
        )
    )

    state = {
        "message": "Sửa lỗi biên dịch",
        "main_tex": "\\documentclass{article}\\begin{document}\\end{document}",
        "bib_content": "",
        "openai_client": mock_client,
        "steps": [],
    }

    result = await reason_and_plan(state)
    new_events = result.get("new_events", [])
    assert any(ev.get("event") == "error" for ev in new_events)
    error_event = next(ev for ev in new_events if ev.get("event") == "error")
    assert "401 Unauthorized" in error_event["message"]
