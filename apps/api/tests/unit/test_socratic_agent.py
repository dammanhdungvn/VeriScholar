from unittest.mock import AsyncMock, MagicMock

import pytest
from api.agents.socratic_agent import SCHOLARLY_TOOLS, SocraticAgent


def test_scholarly_tools_schema_definition():
    tool_names = [t["function"]["name"] for t in SCHOLARLY_TOOLS]
    assert "retrieve_paper_evidence" in tool_names
    assert "get_paper_structure" in tool_names

    evidence_tool = next(
        t for t in SCHOLARLY_TOOLS if t["function"]["name"] == "retrieve_paper_evidence"
    )
    assert evidence_tool["type"] == "function"
    assert "query" in evidence_tool["function"]["parameters"]["properties"]
    assert "target_section" in evidence_tool["function"]["parameters"]["properties"]
    assert "query" in evidence_tool["function"]["parameters"]["required"]

    structure_tool = next(
        t for t in SCHOLARLY_TOOLS if t["function"]["name"] == "get_paper_structure"
    )
    assert structure_tool["type"] == "function"
    assert "document_id" in structure_tool["function"]["parameters"]["properties"]


@pytest.mark.asyncio
async def test_socratic_agent_executes_tool_and_yields_citations_and_tokens():
    mock_openai = MagicMock()
    # Mock first response: tool call to retrieve_paper_evidence
    mock_tool_call = MagicMock()
    mock_tool_call.id = "call_abc123"
    mock_tool_call.function.name = "retrieve_paper_evidence"
    mock_tool_call.function.arguments = '{"query": "mục tiêu và phương pháp chính"}'

    # First turn: model decides to call tool
    first_chunk = MagicMock()
    first_chunk.choices = [MagicMock(delta=MagicMock(tool_calls=[mock_tool_call], content=None))]

    # Second turn: model answers with citation marker [Cite:1]
    second_chunk = MagicMock()
    second_chunk.choices = [
        MagicMock(
            delta=MagicMock(
                tool_calls=None,
                content="Mục tiêu của nghiên cứu là... [Cite:1]",
            )
        )
    ]

    mock_openai.chat.completions.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([first_chunk])))(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([second_chunk])))(),
        ]
    )

    retrieval_func = AsyncMock(
        return_value=[
            {
                "content": "Ragas framework evaluates RAG pipelines.",
                "document_id": "doc-1",
                "page_number": 1,
                "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 1]],
                "title": "Ragas: Automated Evaluation",
            }
        ]
    )

    agent = SocraticAgent(openai_client=mock_openai, retrieve_evidence_fn=retrieval_func)
    events = []
    async for event in agent.execute_turn(
        user_query="Hãy tóm tắt bài báo này",
        session_id="sess-1",
        model="gpt-6-luna",
        reasoning_effort="low",
    ):
        events.append(event)

    event_types = [e["type"] for e in events]
    assert "reasoning" in event_types
    assert "citations" in event_types
    assert "token" in event_types
    # Verify citations have bounding box coordinates
    cit_event = next(e for e in events if e["type"] == "citations")
    assert cit_event["citations"][0]["bounding_boxes"] == [[0.1, 0.1, 0.9, 0.3, 1]]
    assert cit_event["citations"][0]["citation_id"] == "cit_1"


@pytest.mark.asyncio
async def test_socratic_agent_direct_response_without_tools():
    mock_openai = MagicMock()
    chunk = MagicMock()
    chunk.choices = [
        MagicMock(
            delta=MagicMock(
                tool_calls=None,
                content="Xin chào! Tôi có thể giúp gì cho bạn?",
            )
        )
    ]

    mock_openai.chat.completions.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk])))(),
        ]
    )

    agent = SocraticAgent(openai_client=mock_openai)
    events = []
    async for event in agent.execute_turn(
        user_query="Xin chào bạn",
        session_id="sess-2",
        model="gpt-4o",
    ):
        events.append(event)

    types = [e["type"] for e in events]
    assert "token" in types
    assert "done" in types
    token_events = [e for e in events if e["type"] == "token"]
    assert token_events[0]["content"] == "Xin chào! Tôi có thể giúp gì cho bạn?"


@pytest.mark.asyncio
async def test_socratic_agent_parameter_dispatch_flagship():
    mock_openai = MagicMock()
    chunk = MagicMock()
    chunk.choices = [MagicMock(delta=MagicMock(tool_calls=None, content="Đã xử lý."))]

    mock_openai.chat.completions.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk])))(),
        ]
    )

    agent = SocraticAgent(openai_client=mock_openai)
    async for _ in agent.execute_turn(
        user_query="Phân tích phương pháp luận",
        session_id="sess-3",
        model="gpt-6-luna",
        reasoning_effort="low",
    ):
        pass

    assert mock_openai.chat.completions.create.called
    call_kwargs = mock_openai.chat.completions.create.call_args.kwargs
    # For gpt-6-luna with reasoning_effort="low", temperature must NOT be 0.3
    assert call_kwargs.get("temperature") != 0.3
    assert call_kwargs.get("reasoning_effort") == "low"
    assert call_kwargs.get("tools") == SCHOLARLY_TOOLS


@pytest.mark.asyncio
async def test_socratic_agent_handles_error_gracefully():
    mock_openai = MagicMock()
    mock_openai.chat.completions.create = AsyncMock(
        side_effect=RuntimeError("Connection timeout to OpenAI")
    )

    agent = SocraticAgent(openai_client=mock_openai)
    events = []
    async for event in agent.execute_turn(
        user_query="Câu hỏi gây lỗi",
        session_id="sess-err",
        model="gpt-6-luna",
    ):
        events.append(event)

    types = [e["type"] for e in events]
    assert "error" in types
    err_event = next(e for e in events if e["type"] == "error")
    assert "Connection timeout" in err_event["message"]


@pytest.mark.asyncio
async def test_socratic_agent_executes_get_paper_structure():
    mock_openai = MagicMock()
    mock_tool_call = MagicMock()
    mock_tool_call.id = "call_struct_1"
    mock_tool_call.function.name = "get_paper_structure"
    mock_tool_call.function.arguments = '{"document_id": "doc-42"}'

    first_chunk = MagicMock()
    first_chunk.choices = [MagicMock(delta=MagicMock(tool_calls=[mock_tool_call], content=None))]

    second_chunk = MagicMock()
    second_chunk.choices = [
        MagicMock(delta=MagicMock(tool_calls=None, content="Cấu trúc bài báo gồm 5 phần chính."))
    ]

    mock_openai.chat.completions.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([first_chunk])))(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([second_chunk])))(),
        ]
    )

    structure_func = AsyncMock(
        return_value={
            "title": "A Survey on Deep Learning",
            "sections": [
                "Introduction",
                "Related Work",
                "Methodology",
                "Experiments",
                "Conclusion",
            ],
        }
    )

    agent = SocraticAgent(openai_client=mock_openai, get_structure_fn=structure_func)
    events = []
    async for event in agent.execute_turn(
        user_query="Bài báo có cấu trúc như thế nào?",
        session_id="sess-struct",
        model="gpt-6-luna",
    ):
        events.append(event)

    assert structure_func.called
    types = [e["type"] for e in events]
    assert "reasoning" in types
    assert "token" in types
    assert "done" in types


@pytest.mark.asyncio
async def test_socratic_agent_handles_empty_retrieval_politely():
    mock_openai = MagicMock()
    mock_tool_call = MagicMock()
    mock_tool_call.id = "call_empty_1"
    mock_tool_call.function.name = "retrieve_paper_evidence"
    mock_tool_call.function.arguments = '{"query": "quantum computing benchmark"}'

    first_chunk = MagicMock()
    first_chunk.choices = [MagicMock(delta=MagicMock(tool_calls=[mock_tool_call], content=None))]

    second_chunk = MagicMock()
    second_chunk.choices = [
        MagicMock(
            delta=MagicMock(
                tool_calls=None,
                content="Bài báo trong phiên không đề cập đến nội dung tính toán lượng tử.",
            )
        )
    ]

    mock_openai.chat.completions.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([first_chunk])))(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([second_chunk])))(),
        ]
    )

    retrieval_empty = AsyncMock(return_value=[])

    agent = SocraticAgent(openai_client=mock_openai, retrieve_evidence_fn=retrieval_empty)
    events = []
    async for event in agent.execute_turn(
        user_query="Bài báo nói gì về quantum computing?",
        session_id="sess-empty",
        model="gpt-6-luna",
    ):
        events.append(event)

    types = [e["type"] for e in events]
    assert "citations" in types
    cit_event = next(e for e in events if e["type"] == "citations")
    assert cit_event["citations"] == []
    token_events = [e for e in events if e["type"] == "token"]
    assert "tính toán lượng tử" in token_events[0]["content"]
