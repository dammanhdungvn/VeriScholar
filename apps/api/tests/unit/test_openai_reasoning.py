"""Unit tests for OpenAI Flagship Reasoning Helper, Real-Reasoning Streaming & Tracing."""

from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.agents.openai_reasoning import (
    DUAL_MODE_WITH_NONE_MODELS,
    REASONING_EFFORT_ORDER,
    RESPONSES_REQUIRED_FOR_TOOLS_MODELS,
    build_responses_reasoning_param,
    extract_chat_completion_delta_parts,
    iter_responses_reasoning_and_text_deltas,
    normalize_reasoning_effort,
    requires_responses_api_for_tools,
    supports_none_reasoning,
)
from api.services.ai_tracing_service import build_reasoning_trace_metadata


class DummyChunk:
    def __init__(self, chunk_type: str, delta: Any = None, **kwargs: Any) -> None:
        self.type = chunk_type
        self.delta = delta
        for k, v in kwargs.items():
            setattr(self, k, v)


def test_flagship_model_constants() -> None:
    assert "gpt-6-astra" in RESPONSES_REQUIRED_FOR_TOOLS_MODELS
    assert "gpt-6.1-sol" in RESPONSES_REQUIRED_FOR_TOOLS_MODELS
    assert "gpt-6-luna" in DUAL_MODE_WITH_NONE_MODELS
    assert "gpt-6.1-terra" in DUAL_MODE_WITH_NONE_MODELS
    assert REASONING_EFFORT_ORDER == ["none", "low", "medium", "high", "xhigh", "max"]


def test_normalize_reasoning_effort() -> None:
    # gpt-6-astra & gpt-6.1-sol: minimum low, never none, preserves xhigh and max
    assert normalize_reasoning_effort("gpt-6-astra", "xhigh") == "xhigh"
    assert normalize_reasoning_effort("gpt-6-astra", "max") == "max"
    assert normalize_reasoning_effort("gpt-6-astra", "none") == "low"
    assert normalize_reasoning_effort("gpt-6-astra", "off") == "low"
    assert normalize_reasoning_effort("gpt-6.1-sol", "none") == "low"
    assert normalize_reasoning_effort("gpt-6.1-sol", "xhigh") == "xhigh"
    assert normalize_reasoning_effort("gpt-6.1-sol", "extra_high") == "xhigh"
    assert normalize_reasoning_effort("gpt-6-astra", "light") == "low"

    # gpt-6-luna & gpt-6.1-terra: supports none, low, medium, high, xhigh, max
    assert normalize_reasoning_effort("gpt-6-luna", "none") == "none"
    assert normalize_reasoning_effort("gpt-6-luna", "off") == "none"
    assert normalize_reasoning_effort("gpt-6-luna", "xhigh") == "xhigh"
    assert normalize_reasoning_effort("gpt-6-luna", "max") == "max"
    assert normalize_reasoning_effort("gpt-6.1-terra", "none") == "none"
    assert normalize_reasoning_effort("gpt-6.1-terra", "high") == "high"

    # Non-reasoning models return None
    assert normalize_reasoning_effort("gpt-4o-mini", "high") is None
    assert normalize_reasoning_effort("gpt-4o", "medium") is None
    assert normalize_reasoning_effort("gpt-4o-mini", "none") is None


def test_supports_none_reasoning() -> None:
    assert supports_none_reasoning("gpt-6-luna") is True
    assert supports_none_reasoning("gpt-6.1-terra") is True
    assert supports_none_reasoning("gpt-6-astra") is False
    assert supports_none_reasoning("gpt-6.1-sol") is False
    assert supports_none_reasoning("gpt-4o-mini") is False


def test_requires_responses_api_for_tools() -> None:
    assert requires_responses_api_for_tools("gpt-6-astra") is True
    assert requires_responses_api_for_tools("gpt-6.1-sol") is True
    assert requires_responses_api_for_tools("gpt-6-luna") is False
    assert requires_responses_api_for_tools("gpt-4o") is False
    assert requires_responses_api_for_tools("gpt-4o-mini") is False


def test_build_responses_reasoning_param() -> None:
    assert build_responses_reasoning_param("gpt-6.1-sol", "xhigh") == {
        "effort": "xhigh",
        "summary": "auto",
    }
    assert build_responses_reasoning_param("gpt-6-luna", "none") == {"effort": "none"}
    assert build_responses_reasoning_param("gpt-6-astra", "none") == {
        "effort": "low",
        "summary": "auto",
    }
    assert build_responses_reasoning_param("gpt-4o-mini", "high") is None
    assert build_responses_reasoning_param("gpt-6-luna", "high", summary="detailed") == {
        "effort": "high",
        "summary": "detailed",
    }


def test_iter_responses_reasoning_and_text_deltas() -> None:
    # 1. response.reasoning_summary_text.delta
    chunk1 = DummyChunk("response.reasoning_summary_text.delta", delta="Investigating citations")
    res1 = iter_responses_reasoning_and_text_deltas(chunk1, has_prior_summary_text=False)
    assert res1 == [{"type": "reasoning", "text": "Investigating citations"}]

    # 2. response.reasoning_summary_part.added with prior text -> separator \n\n
    chunk2 = DummyChunk("response.reasoning_summary_part.added")
    res2_with = iter_responses_reasoning_and_text_deltas(chunk2, has_prior_summary_text=True)
    assert res2_with == [{"type": "reasoning", "text": "\n\n"}]

    # 3. response.reasoning_summary_part.added without prior text -> empty
    res2_without = iter_responses_reasoning_and_text_deltas(chunk2, has_prior_summary_text=False)
    assert res2_without == []

    # 4. response.reasoning_text.delta and response.reasoning.delta
    chunk3 = DummyChunk("response.reasoning_text.delta", delta="Reasoning step")
    assert iter_responses_reasoning_and_text_deltas(chunk3, False) == [
        {"type": "reasoning", "text": "Reasoning step"}
    ]
    chunk4 = {"type": "response.reasoning.delta", "delta": "Alternative delta"}
    assert iter_responses_reasoning_and_text_deltas(chunk4, False) == [
        {"type": "reasoning", "text": "Alternative delta"}
    ]

    # 5. response.output_text.delta and response.text.delta
    chunk5 = DummyChunk("response.output_text.delta", delta="Synthesized paper findings.")
    assert iter_responses_reasoning_and_text_deltas(chunk5, False) == [
        {"type": "delta", "text": "Synthesized paper findings."}
    ]
    chunk6 = {"type": "response.text.delta", "delta": " More tokens"}
    assert iter_responses_reasoning_and_text_deltas(chunk6, False) == [
        {"type": "delta", "text": " More tokens"}
    ]


def test_extract_chat_completion_delta_parts() -> None:
    # Reasoning content delta
    delta1 = MagicMock(reasoning_content="Decomposing query", content=None)
    assert extract_chat_completion_delta_parts(delta1) == [
        {"type": "reasoning", "text": "Decomposing query"}
    ]

    # Output text delta
    delta2 = MagicMock(reasoning_content=None, content="Final answer token")
    assert extract_chat_completion_delta_parts(delta2) == [
        {"type": "delta", "text": "Final answer token"}
    ]

    # Dict delta
    delta3 = {"reasoning_content": "Thinking in dict", "content": "Text in dict"}
    assert extract_chat_completion_delta_parts(delta3) == [
        {"type": "reasoning", "text": "Thinking in dict"},
        {"type": "delta", "text": "Text in dict"},
    ]


def test_build_reasoning_trace_metadata() -> None:
    meta = build_reasoning_trace_metadata(
        model="gpt-6-astra",
        reasoning_effort="xhigh",
        thought_duration_seconds=3.4567,
        worked_seconds=5.1234,
    )
    assert meta["model"] == "gpt-6-astra"
    assert meta["reasoning_effort"] == "xhigh"
    assert meta["thought_duration_seconds"] == 3.457
    assert meta["worked_seconds"] == 5.123


@pytest.mark.asyncio
async def test_latex_coauthor_agent_responses_reasoning_param() -> None:
    from api.agents.latex_coauthor_agent import LatexCoauthorAgent

    captured_kwargs: list[dict[str, Any]] = []

    mock_client = MagicMock()
    mock_responses = MagicMock()

    async def _mock_stream():
        yield DummyChunk("response.reasoning_summary_text.delta", delta="Refining LaTeX equations")
        yield DummyChunk("response.output_text.delta", delta="Updated main.tex")
        yield DummyChunk("response.completed")

    def _mock_create(**kwargs: Any):
        captured_kwargs.append(kwargs)
        return _mock_stream()

    mock_responses.create = MagicMock(side_effect=_mock_create)
    mock_client.responses = mock_responses

    agent = LatexCoauthorAgent(openai_client=mock_client)
    events: list[dict[str, Any]] = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Optimize equation formatting",
        main_tex="\\begin{equation}x=1\\end{equation}",
        bib_content="",
        model="gpt-6-astra",
        reasoning_effort="xhigh",
    ):
        events.append(ev)

    assert len(captured_kwargs) > 0
    assert captured_kwargs[0]["reasoning"] == {"effort": "xhigh", "summary": "auto"}

    reasoning_events = [e for e in events if e.get("type") == "reasoning"]
    assert len(reasoning_events) > 0
    assert any("Refining LaTeX equations" in str(e) for e in reasoning_events)


@pytest.mark.asyncio
async def test_socratic_agent_responses_reasoning_param() -> None:
    from api.agents.socratic_agent import SocraticAgent

    captured_kwargs: list[dict[str, Any]] = []

    mock_client = MagicMock()
    mock_responses = MagicMock()

    async def _mock_stream():
        yield DummyChunk(
            "response.reasoning_summary_text.delta", delta="Analyzing methodology section"
        )
        yield DummyChunk("response.output_text.delta", delta="Found evidence in page 4")
        yield DummyChunk("response.completed")

    def _mock_create(**kwargs: Any):
        captured_kwargs.append(kwargs)
        return _mock_stream()

    mock_responses.create = MagicMock(side_effect=_mock_create)
    mock_client.responses = mock_responses

    agent = SocraticAgent(
        openai_client=mock_client,
        retrieve_evidence_fn=AsyncMock(return_value=[]),
        get_structure_fn=AsyncMock(return_value={}),
    )

    events: list[dict[str, Any]] = []
    async for ev in agent.execute_turn(
        user_query="What dataset was evaluated?",
        session_id=str(uuid4()),
        model="gpt-6-astra",
        reasoning_effort="xhigh",
    ):
        events.append(ev)

    assert len(captured_kwargs) > 0
    assert captured_kwargs[0]["reasoning"] == {"effort": "xhigh", "summary": "auto"}
    reasoning_events = [e for e in events if e.get("type") == "reasoning"]
    assert len(reasoning_events) > 0
    assert any("Analyzing methodology section" in str(e.get("content")) for e in reasoning_events)


@pytest.mark.asyncio
async def test_graph_agent_responses_reasoning_param() -> None:
    from api.agents.graph_agent import GraphAgent

    captured_kwargs: list[dict[str, Any]] = []

    mock_client = MagicMock()
    mock_responses = MagicMock()

    async def _mock_stream():
        yield DummyChunk(
            "response.reasoning_summary_text.delta", delta="Traversing citation clusters"
        )
        yield DummyChunk("response.output_text.delta", delta="Knowledge graph node verified")
        yield DummyChunk("response.completed")

    def _mock_create(**kwargs: Any):
        captured_kwargs.append(kwargs)
        return _mock_stream()

    mock_responses.create = MagicMock(side_effect=_mock_create)
    mock_client.responses = mock_responses

    agent = GraphAgent(openai_client=mock_client)
    events: list[dict[str, Any]] = []
    async for ev in agent.stream_chat(
        user_id=uuid4(),
        message="Find related concepts",
        model="gpt-6-astra",
        reasoning_effort="xhigh",
    ):
        events.append(ev)

    assert len(captured_kwargs) > 0
    assert captured_kwargs[0]["reasoning"] == {"effort": "xhigh", "summary": "auto"}
    reasoning_events = [e for e in events if e.get("type") == "reasoning"]
    assert len(reasoning_events) > 0
    assert any("Traversing citation clusters" in str(e) for e in reasoning_events)


@pytest.mark.asyncio
async def test_graph_rag_service_synthesize_answer_does_not_emit_static_steps_on_real_llm_reasoning() -> (
    None
):
    from api.services.graph_rag_service import GraphRagService

    mock_client = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message = MagicMock(
        content="Đây là câu trả lời học thuật từ đồ thị tri thức.",
        reasoning_content="Đã phân tích 5 bài báo và kiểm chứng minh chứng thực nghiệm.",
    )
    mock_client.chat = MagicMock()
    mock_client.chat.completions = MagicMock()
    mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(choices=[mock_choice]))

    service = GraphRagService(openai_client=mock_client)
    answer, trace = await service._synthesize_answer(
        query="So sánh Transformer và RNN",
        mode="hybrid",
        summaries=[],
        nodes=[{"type": "Paper", "name": "Attention Is All You Need"}],
        edges=[],
        evidence=[{"page_number": 3, "chunk_text": "Self-attention mechanism"}],
        model="gpt-6-astra",
        reasoning_effort="xhigh",
    )

    assert "Đây là câu trả lời học thuật" in answer
    assert "[Bước 1" not in trace
    assert "Đã phân tích 5 bài báo" in trace


@pytest.mark.asyncio
async def test_session_chat_service_streaming_does_not_emit_static_steps_on_real_llm_reasoning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    from api.schemas.session import SessionChatMessageRequest
    from api.services.session_chat_service import SessionChatService

    mock_db = MagicMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))
        )
    )
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()
    mock_db.rollback = AsyncMock()

    mock_openai_client = MagicMock()
    mock_responses = MagicMock()

    async def _mock_stream():
        yield DummyChunk(
            "response.reasoning_summary_text.delta",
            delta="Phân tích kiến trúc học sâu...",
        )
        yield DummyChunk("response.output_text.delta", delta="Mô hình Transformer được đề xuất.")
        yield DummyChunk("response.completed")

    mock_responses.create = MagicMock(return_value=_mock_stream())
    mock_openai_client.responses = mock_responses

    mock_session = MagicMock()
    mock_session.is_archived = False
    mock_db_res = MagicMock()
    mock_db_res.scalar_one_or_none = MagicMock(return_value=mock_session)
    mock_db_res.scalars = MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))

    service = SessionChatService(db=mock_db, openai_client=mock_openai_client)
    monkeypatch.setattr(
        service,
        "retrieve_and_prepare_context",
        AsyncMock(return_value=([], [], False)),
    )
    monkeypatch.setattr(
        service,
        "_safe_db_execute",
        AsyncMock(return_value=mock_db_res),
    )
    monkeypatch.setattr(
        service,
        "_safe_db_add",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        service,
        "_safe_db_commit",
        AsyncMock(return_value=None),
    )

    req = SessionChatMessageRequest(
        question="Phân tích kiến trúc Transformer",
        scope="single_paper",
        model="gpt-6-astra",
        reasoning_effort="xhigh",
    )

    thoughts: list[str] = []
    tokens: list[str] = []
    async for raw_sse in service.stream_chat_response(
        session_id=uuid4(),
        user_id=uuid4(),
        request=req,
        is_disconnected=AsyncMock(return_value=False),
    ):
        for line in raw_sse.splitlines():
            if line.startswith("data: ") and line != "data: [DONE]":
                try:
                    payload = json.loads(line[6:])
                    if "thought" in payload:
                        thoughts.append(payload["thought"])
                    if "token" in payload:
                        tokens.append(payload["token"])
                except Exception:
                    pass

    full_thoughts = "".join(thoughts)
    full_tokens = "".join(tokens)

    assert "Phân tích kiến trúc học sâu..." in full_thoughts
    assert "[Bước 1" not in full_thoughts
    assert "[Bước 2" not in full_thoughts
    assert "Mô hình Transformer" in full_tokens


@pytest.mark.asyncio
async def test_session_chat_service_crag_abstention_does_not_duplicate_steps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    from api.schemas.session import SessionChatMessageRequest
    from api.services.session_chat_service import SessionChatService

    mock_db = MagicMock()
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()
    mock_db.rollback = AsyncMock()

    mock_session = MagicMock()
    mock_session.is_archived = False
    mock_db_res = MagicMock()
    mock_db_res.scalar_one_or_none = MagicMock(return_value=mock_session)
    mock_db_res.scalars = MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))

    mock_openai_client = MagicMock()
    mock_responses = MagicMock()
    mock_openai_client.responses = mock_responses

    service = SessionChatService(db=mock_db, openai_client=mock_openai_client)
    # Simulate CRAG active abstention (crag_abstain=True) with can_use_llm=True
    monkeypatch.setattr(
        service,
        "retrieve_and_prepare_context",
        AsyncMock(return_value=([], [], True)),
    )
    monkeypatch.setattr(
        service,
        "_safe_db_execute",
        AsyncMock(return_value=mock_db_res),
    )
    monkeypatch.setattr(
        service,
        "_safe_db_add",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        service,
        "_safe_db_commit",
        AsyncMock(return_value=None),
    )

    req = SessionChatMessageRequest(
        question="Chi tiết công thức không có trong tài liệu?",
        scope="single_paper",
        model="gpt-6-astra",
        reasoning_effort="xhigh",
    )

    thoughts: list[str] = []
    async for raw_sse in service.stream_chat_response(
        session_id=uuid4(),
        user_id=uuid4(),
        request=req,
        is_disconnected=AsyncMock(return_value=False),
    ):
        for line in raw_sse.splitlines():
            if line.startswith("data: ") and line != "data: [DONE]":
                try:
                    payload = json.loads(line[6:])
                    if "thought" in payload:
                        thoughts.append(payload["thought"])
                except Exception:
                    pass

    full_thoughts = "".join(thoughts)
    # Step 1 and Step 2 must be emitted exactly once in the fallback trace, never duplicated
    assert full_thoughts.count("Bước 1") == 1
    assert full_thoughts.count("Bước 2") == 1
    assert full_thoughts.count("Bước 3") == 1
    assert full_thoughts.count("Bước 4") == 1


@pytest.mark.asyncio
async def test_graph_rag_service_synthesize_answer_defensive_unpacking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from api.services.graph_rag_service import GraphRagService

    service = GraphRagService(openai_client=MagicMock())

    # 1. Plain str return from legacy mock / caller
    monkeypatch.setattr(
        service,
        "_call_openai_synthesis",
        AsyncMock(return_value="Nội dung tổng hợp học thuật dạng plain text."),
    )
    ans1, trace1 = await service._synthesize_answer(
        query="So sánh Transformer và RNN",
        mode="hybrid",
        summaries=[],
        nodes=[],
        edges=[],
        evidence=[],
        model="gpt-6-luna",
    )
    assert ans1 == "Nội dung tổng hợp học thuật dạng plain text."
    assert "[Bước 1" in trace1

    # 2. 2-tuple return (content, reasoning)
    monkeypatch.setattr(
        service,
        "_call_openai_synthesis",
        AsyncMock(return_value=("Nội dung trả lời.", "Lý luận chi tiết từ mô hình.")),
    )
    ans2, trace2 = await service._synthesize_answer(
        query="So sánh Transformer và RNN",
        mode="hybrid",
        summaries=[],
        nodes=[],
        edges=[],
        evidence=[],
        model="gpt-6-astra",
    )
    assert ans2 == "Nội dung trả lời."
    assert trace2 == "Lý luận chi tiết từ mô hình."
    assert "[Bước 1" not in trace2
