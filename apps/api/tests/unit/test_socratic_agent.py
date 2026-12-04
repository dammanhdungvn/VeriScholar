from unittest.mock import AsyncMock, MagicMock

import pytest
from api.agents.socratic_agent import (
    RESPONSES_SCHOLARLY_TOOLS,
    SCHOLARLY_TOOLS,
    SocraticAgent,
)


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


def test_responses_scholarly_tools_flat_schema_definition():
    from api.agents.socratic_agent import RESPONSES_SCHOLARLY_TOOLS

    tool_names = [t["name"] for t in RESPONSES_SCHOLARLY_TOOLS]
    assert "retrieve_paper_evidence" in tool_names
    assert "get_paper_structure" in tool_names

    evidence_tool = next(
        t for t in RESPONSES_SCHOLARLY_TOOLS if t["name"] == "retrieve_paper_evidence"
    )
    assert evidence_tool["type"] == "function"
    assert "function" not in evidence_tool  # Must be flat, not nested
    assert "parameters" in evidence_tool
    assert "query" in evidence_tool["parameters"]["required"]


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
    assert "timeline_item" in event_types
    assert "citations" in event_types
    assert "token" in event_types
    tl_done = [
        e["data"]
        for e in events
        if e["type"] == "timeline_item" and e.get("data", {}).get("status") == "done"
    ]
    assert tl_done and "Ragas framework" in (tl_done[0].get("output") or "")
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
    # For flagship reasoning models in /v1/chat/completions with function tools,
    # OpenAI strictly requires reasoning_effort="none" to prevent HTTP 400 errors.
    assert call_kwargs.get("reasoning_effort") == "none"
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
    assert "timeline_item" in types
    assert "token" in types
    assert "done" in types
    tl_done = [
        e["data"]
        for e in events
        if e["type"] == "timeline_item" and e.get("data", {}).get("status") == "done"
    ]
    assert tl_done and "Introduction" in (tl_done[0].get("output") or "")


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


@pytest.mark.asyncio
async def test_socratic_agent_normalizes_pydantic_completion_usage():
    """Verify that chunk.usage with .model_dump() (Pydantic v2) is normalized into dict."""
    mock_openai = MagicMock()

    class MockCompletionUsage:
        def __init__(self, prompt: int, completion: int, total: int):
            self.prompt_tokens = prompt
            self.completion_tokens = completion
            self.total_tokens = total

        def model_dump(self):
            return {
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
                "completion_tokens_details": {"reasoning_tokens": 15},
            }

    chunk = MagicMock()
    chunk.choices = [MagicMock(delta=MagicMock(tool_calls=None, content="Hoàn thành phân tích."))]
    chunk.usage = MockCompletionUsage(prompt=120, completion=45, total=165)

    mock_openai.chat.completions.create = AsyncMock(
        return_value=AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk])))()
    )

    agent = SocraticAgent(openai_client=mock_openai)
    events = []
    async for event in agent.execute_turn(
        user_query="Câu hỏi kiểm tra usage",
        session_id="sess-usage",
        model="gpt-6-luna",
    ):
        events.append(event)

    done_evt = next(e for e in events if e["type"] == "done")
    assert isinstance(done_evt.get("usage"), dict)
    assert done_evt["usage"]["prompt_tokens"] == 120
    assert done_evt["usage"]["completion_tokens"] == 45
    assert done_evt["usage"]["total_tokens"] == 165


@pytest.mark.asyncio
async def test_socratic_agent_sequential_citation_ids_across_multi_step_iterations():
    """Verify citations across multi-step tool calls receive strictly unique sequential IDs."""
    mock_openai = MagicMock()

    # Tool call 1
    call1 = MagicMock()
    call1.id = "call_step1"
    call1.function.name = "retrieve_paper_evidence"
    call1.function.arguments = '{"query": "phương pháp 1"}'
    chunk1 = MagicMock()
    chunk1.choices = [MagicMock(delta=MagicMock(tool_calls=[call1], content=None))]

    # Tool call 2
    call2 = MagicMock()
    call2.id = "call_step2"
    call2.function.name = "retrieve_paper_evidence"
    call2.function.arguments = '{"query": "phương pháp 2"}'
    chunk2 = MagicMock()
    chunk2.choices = [MagicMock(delta=MagicMock(tool_calls=[call2], content=None))]

    # Final answer
    chunk3 = MagicMock()
    chunk3.choices = [
        MagicMock(delta=MagicMock(tool_calls=None, content="Tổng hợp cả hai phương pháp."))
    ]

    mock_openai.chat.completions.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk1])))(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk2])))(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk3])))(),
        ]
    )

    # Retrieval func returns citations with identical preexisting citation_id="cit_1"
    retrieval_func = AsyncMock(
        side_effect=[
            [
                {
                    "citation_id": "cit_1",
                    "content": "Bằng chứng đợt 1 - đoạn A",
                    "page_number": 1,
                    "bounding_boxes": [[0.1, 0.1, 0.5, 0.3, 1]],
                },
                {
                    "citation_id": "cit_2",
                    "content": "Bằng chứng đợt 1 - đoạn B",
                    "page_number": 2,
                    "bounding_boxes": [[0.1, 0.4, 0.5, 0.6, 2]],
                },
            ],
            [
                {
                    "citation_id": "cit_1",  # Same preexisting ID, must be reindexed
                    "content": "Bằng chứng đợt 2 - đoạn C",
                    "page_number": 3,
                    "bounding_boxes": [[0.2, 0.1, 0.6, 0.3, 3]],
                },
                {
                    "citation_id": "cit_2",  # Same preexisting ID, must be reindexed
                    "content": "Bằng chứng đợt 2 - đoạn D",
                    "page_number": 4,
                    "bounding_boxes": [[0.2, 0.4, 0.6, 0.6, 4]],
                },
            ],
        ]
    )

    agent = SocraticAgent(openai_client=mock_openai, retrieve_evidence_fn=retrieval_func)
    events = []
    async for event in agent.execute_turn(
        user_query="So sánh phương pháp",
        session_id="sess-multistep",
        model="gpt-6-luna",
    ):
        events.append(event)

    done_evt = next(e for e in events if e["type"] == "done")
    all_cits = done_evt.get("citations", [])
    assert len(all_cits) == 4

    cids = [c["citation_id"] for c in all_cits]
    assert cids == ["cit_1", "cit_2", "cit_3", "cit_4"], f"Expected sequential IDs, got {cids}"


@pytest.mark.asyncio
async def test_socratic_agent_deduplicates_citations_across_tool_calls():
    """Verify duplicate chunks across turns reuse existing citation and avoid duplicate IDs."""
    mock_openai = MagicMock()

    call1 = MagicMock()
    call1.id = "call_step1"
    call1.function.name = "retrieve_paper_evidence"
    call1.function.arguments = '{"query": "attention mechanism"}'
    chunk1 = MagicMock()
    chunk1.choices = [MagicMock(delta=MagicMock(tool_calls=[call1], content=None))]

    call2 = MagicMock()
    call2.id = "call_step2"
    call2.function.name = "retrieve_paper_evidence"
    call2.function.arguments = '{"query": "multi-head attention"}'
    chunk2 = MagicMock()
    chunk2.choices = [MagicMock(delta=MagicMock(tool_calls=[call2], content=None))]

    chunk3 = MagicMock()
    chunk3.choices = [
        MagicMock(delta=MagicMock(tool_calls=None, content="Cả hai phần đều trích từ tài liệu."))
    ]

    mock_openai.chat.completions.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk1])))(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk2])))(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk3])))(),
        ]
    )

    shared_chunk = {
        "document_id": "doc-shared",
        "title": "Attention Paper",
        "page_number": 1,
        "content": "Self-attention connects all positions with a constant number of operations.",
        "bounding_boxes": [[0.1, 0.1, 0.5, 0.3, 1]],
    }
    new_chunk = {
        "document_id": "doc-shared",
        "title": "Attention Paper",
        "page_number": 2,
        "content": "Multi-head attention allows the model to jointly attend to information.",
        "bounding_boxes": [[0.1, 0.4, 0.5, 0.6, 2]],
    }

    retrieval_func = AsyncMock(
        side_effect=[
            [shared_chunk],
            [shared_chunk, new_chunk],  # Second call returns shared_chunk again + new_chunk
        ]
    )

    agent = SocraticAgent(openai_client=mock_openai, retrieve_evidence_fn=retrieval_func)
    events = []
    async for event in agent.execute_turn(
        user_query="Giải thích cơ chế attention",
        session_id="sess-dedup",
        model="gpt-6-luna",
        max_tool_iterations=3,
    ):
        events.append(event)

    done_evt = next(e for e in events if e["type"] == "done")
    all_cits = done_evt.get("citations", [])
    # Should only have 2 unique citations, not 3
    assert len(all_cits) == 2
    assert [c["citation_id"] for c in all_cits] == ["cit_1", "cit_2"]

    # Verify tool call 2 received message referring to [Cite:1] and [Cite:2]
    create_calls = mock_openai.chat.completions.create.call_args_list
    assert len(create_calls) == 3
    turn2_messages = create_calls[2].kwargs["messages"]
    tool2_message = next(
        m
        for m in turn2_messages
        if m.get("role") == "tool" and m.get("tool_call_id") == "call_step2"
    )
    assert "[Cite:1]" in tool2_message["content"]
    assert "[Cite:2]" in tool2_message["content"]
    # Final iteration must force tool_choice="none" and set reasoning_effort="none" to prevent OpenAI 400
    assert create_calls[2].kwargs.get("tool_choice") == "none"
    assert create_calls[2].kwargs.get("reasoning_effort") == "none"
    assert "[Cite:1]" in tool2_message["content"]
    assert "[Cite:2]" in tool2_message["content"]


@pytest.mark.asyncio
async def test_socratic_agent_executes_responses_api_with_native_reasoning_and_tools():
    mock_openai = MagicMock()
    # Mock responses.create
    mock_item_fc = MagicMock(
        type="function_call", call_id="resp_call_1", name="retrieve_paper_evidence"
    )
    chunk_item_added = MagicMock(type="response.output_item.added", item=mock_item_fc)
    chunk_arg_delta = MagicMock(
        type="response.function_call_arguments.delta", delta='{"query": "mục tiêu"}'
    )
    chunk_arg_done = MagicMock(type="response.function_call_arguments.done")
    chunk_item_done = MagicMock(type="response.output_item.done", item=mock_item_fc)

    chunk_token = MagicMock(
        type="response.output_text.delta", delta="Khung đánh giá Ragas [Cite:1]"
    )
    chunk_completed = MagicMock(
        type="response.completed",
        response=MagicMock(usage={"total_tokens": 100}, id="resp_123"),
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            AsyncMock(
                __aiter__=AsyncMock(
                    return_value=iter(
                        [chunk_item_added, chunk_arg_delta, chunk_arg_done, chunk_item_done]
                    )
                )
            )(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk_token, chunk_completed])))(),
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
        user_query="Tóm tắt bài báo Ragas",
        session_id="sess-resp-1",
        model="gpt-6-luna",
        reasoning_effort="low",
    ):
        events.append(event)

    types = [e["type"] for e in events]
    assert "citations" in types
    assert "token" in types
    assert "done" in types
    assert any(
        "Khung đánh giá Ragas [Cite:1]" in e.get("content", "")
        for e in events
        if e["type"] == "token"
    )
    # Verify responses.create was called with reasoning effort
    first_call_kwargs = mock_openai.responses.create.call_args_list[0].kwargs
    assert first_call_kwargs.get("reasoning", {}).get("effort") == "low"
    assert first_call_kwargs.get("tools") == RESPONSES_SCHOLARLY_TOOLS


@pytest.mark.asyncio
async def test_socratic_agent_responses_api_chains_previous_response_id():
    mock_openai = MagicMock()
    mock_item_fc = MagicMock(
        type="function_call", call_id="resp_call_1", name="retrieve_paper_evidence"
    )
    chunk_item_added = MagicMock(type="response.output_item.added", item=mock_item_fc)
    chunk_arg_delta = MagicMock(
        type="response.function_call_arguments.delta", delta='{"query": "mục tiêu"}'
    )
    chunk_item_done = MagicMock(type="response.output_item.done", item=mock_item_fc)
    chunk_completed_1 = MagicMock(
        type="response.completed",
        response=MagicMock(usage={"total_tokens": 50}, id="resp_prev_999"),
    )

    chunk_token = MagicMock(type="response.output_text.delta", delta="Kết quả nghiên cứu.")
    chunk_completed_2 = MagicMock(
        type="response.completed",
        response=MagicMock(usage={"total_tokens": 100}, id="resp_final_1000"),
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            AsyncMock(
                __aiter__=AsyncMock(
                    return_value=iter(
                        [chunk_item_added, chunk_arg_delta, chunk_item_done, chunk_completed_1]
                    )
                )
            )(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk_token, chunk_completed_2])))(),
        ]
    )

    retrieval_func = AsyncMock(return_value=[])

    agent = SocraticAgent(openai_client=mock_openai, retrieve_evidence_fn=retrieval_func)
    async for _ in agent.execute_turn(
        user_query="Câu hỏi kiểm tra chaining",
        session_id="sess-chain",
        model="gpt-6-luna",
    ):
        pass

    assert mock_openai.responses.create.call_count == 2
    second_call_kwargs = mock_openai.responses.create.call_args_list[1].kwargs
    assert second_call_kwargs.get("previous_response_id") == "resp_prev_999"
    assert second_call_kwargs.get("input") == [
        {
            "type": "function_call_output",
            "call_id": "resp_call_1",
            "output": "Không tìm thấy đoạn trích hoặc bằng chứng phù hợp trong bài báo.",
        }
    ]


@pytest.mark.asyncio
async def test_socratic_agent_responses_api_fallback_to_chat_completions_on_404():
    mock_openai = MagicMock()

    class Mock404Error(Exception):
        status_code = 404

    mock_openai.responses.create = AsyncMock(side_effect=Mock404Error("Endpoint not found (404)"))

    chunk = MagicMock()
    chunk.choices = [MagicMock(delta=MagicMock(tool_calls=None, content="Fallback thành công."))]
    mock_openai.chat.completions.create = AsyncMock(
        return_value=AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk])))()
    )

    agent = SocraticAgent(openai_client=mock_openai)
    events = []
    async for event in agent.execute_turn(
        user_query="Kiểm tra fallback 404",
        session_id="sess-404",
        model="gpt-6-luna",
    ):
        events.append(event)

    types = [e["type"] for e in events]
    assert "token" in types
    assert any(
        "Fallback thành công." in e.get("content", "") for e in events if e["type"] == "token"
    )
    assert mock_openai.chat.completions.create.called


@pytest.mark.asyncio
async def test_socratic_agent_responses_api_404_dynamically_falls_back_to_chat_completions(caplog):
    import logging

    import openai

    mock_openai = MagicMock()
    # responses.create raises NotFoundError (HTTP 404: /v1/responses not supported on proxy)
    mock_openai.responses.create = AsyncMock(
        side_effect=openai.NotFoundError(
            "Endpoint /v1/responses not found",
            response=MagicMock(status_code=404),
            body={},
        )
    )
    # chat.completions.create succeeds
    chunk = MagicMock()
    chunk.choices = [
        MagicMock(
            delta=MagicMock(
                tool_calls=None,
                content="Fallback chat completion success.",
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
    with caplog.at_level(logging.WARNING):
        async for event in agent.execute_turn(
            user_query="Kiểm tra fallback 404",
            session_id="sess-fallback-404",
            model="gpt-6-luna",
        ):
            events.append(event)

    types = [e["type"] for e in events]
    assert "token" in types
    assert any(
        "Fallback chat completion success." in e.get("content", "")
        for e in events
        if e["type"] == "token"
    )
    assert mock_openai.chat.completions.create.called
    assert (
        "Responses API endpoint not found (404). Falling back transparently to Chat Completions."
        in caplog.text
    )


@pytest.mark.asyncio
async def test_socratic_agent_registers_and_executes_visual_page_inspection():
    from api.agents.socratic_agent import RESPONSES_SCHOLARLY_TOOLS, SCHOLARLY_TOOLS, SocraticAgent

    # 1. Verify schema definitions
    responses_tool_names = [
        t["name"] for t in RESPONSES_SCHOLARLY_TOOLS if t.get("type") == "function"
    ]
    assert "inspect_paper_page_visual" in responses_tool_names

    chat_tool_names = [
        t["function"]["name"] for t in SCHOLARLY_TOOLS if t.get("type") == "function"
    ]
    assert "inspect_paper_page_visual" in chat_tool_names

    # 2. Verify agent execution calling visual inspection
    mock_visual_fn = AsyncMock(
        return_value=(
            "| Model | BLEU |\n|---|---|\n| Transformer | 28.4 |",
            {"prompt_tokens": 1500, "completion_tokens": 120},
            {"page_number": 8, "title": "Attention Paper", "document_id": "doc-123"},
        )
    )
    mock_openai = MagicMock()
    mock_fc = MagicMock(id="call_vis_1")
    mock_fc.function.name = "inspect_paper_page_visual"
    mock_fc.function.arguments = '{"page_number": 8, "focus": "Table 2"}'
    chunk_call = MagicMock(choices=[MagicMock(delta=MagicMock(tool_calls=[mock_fc], content=None))])
    chunk_synth = MagicMock(
        choices=[MagicMock(delta=MagicMock(tool_calls=None, content="Bảng số liệu Table 2:"))]
    )
    mock_openai.chat.completions.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk_call])))(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk_synth])))(),
        ]
    )

    agent = SocraticAgent(openai_client=mock_openai, inspect_page_visual_fn=mock_visual_fn)
    events = []
    async for evt in agent.execute_turn(
        user_query="Số liệu Table 2", session_id="s1", model="gpt-6-luna"
    ):
        events.append(evt)

    types = [e["type"] for e in events]
    assert "citations" in types
    assert "token" in types
    assert mock_visual_fn.called

    cit_event = next(e for e in events if e["type"] == "citations")
    assert cit_event["citations"][0]["bounding_boxes"] == [[0.0, 0.0, 1.0, 1.0, 8]]
    assert cit_event["citations"][0]["page_number"] == 8
    assert cit_event["citations"][0]["document_id"] == "doc-123"

    done_event = next(e for e in events if e["type"] == "done")
    assert done_event["usage"] is not None
    assert done_event["usage"]["prompt_tokens"] >= 1500
    assert done_event["usage"]["completion_tokens"] >= 120


@pytest.mark.asyncio
async def test_socratic_agent_executes_visual_page_inspection_responses_api():
    from api.agents.socratic_agent import SocraticAgent

    mock_visual_fn = AsyncMock(
        return_value=(
            "| Model | BLEU |\n|---|---|\n| Transformer | 28.4 |",
            {"prompt_tokens": 1500, "completion_tokens": 120},
            {"page_number": 8, "title": "Attention Paper", "document_id": "doc-123"},
        )
    )
    mock_openai = MagicMock()
    mock_item_fc = MagicMock(
        type="function_call",
        call_id="call_resp_vis_1",
        name="inspect_paper_page_visual",
        arguments='{"page_number": 8, "focus": "Table 2"}',
    )
    chunk_item_added = MagicMock(type="response.output_item.added", item=mock_item_fc)
    chunk_item_done = MagicMock(type="response.output_item.done", item=mock_item_fc)

    chunk_token = MagicMock(
        type="response.output_text.delta", delta="Bảng số liệu Table 2: BLEU 28.4 [Cite:1]"
    )
    chunk_completed = MagicMock(
        type="response.completed",
        response=MagicMock(
            usage={"prompt_tokens": 300, "completion_tokens": 50, "total_tokens": 350},
            id="resp_vis_1",
        ),
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            AsyncMock(
                __aiter__=AsyncMock(return_value=iter([chunk_item_added, chunk_item_done]))
            )(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk_token, chunk_completed])))(),
        ]
    )

    agent = SocraticAgent(openai_client=mock_openai, inspect_page_visual_fn=mock_visual_fn)
    events = []
    async for evt in agent.execute_turn(
        user_query="Số liệu Table 2", session_id="s1", model="gpt-6-luna"
    ):
        events.append(evt)

    types = [e["type"] for e in events]
    assert "citations" in types
    assert "token" in types
    assert mock_visual_fn.called

    cit_event = next(e for e in events if e["type"] == "citations")
    assert cit_event["citations"][0]["bounding_boxes"] == [[0.0, 0.0, 1.0, 1.0, 8]]
    assert cit_event["citations"][0]["page_number"] == 8

    done_event = next(e for e in events if e["type"] == "done")
    assert done_event["usage"] is not None
    # 300 + 1500 = 1800 prompt tokens
    assert done_event["usage"]["prompt_tokens"] == 1800
    # 50 + 120 = 170 completion tokens
    assert done_event["usage"]["completion_tokens"] == 170


def test_process_and_register_visual_citation_sanitizes_verbose_prompt_focus():
    """Verify that verbose prompt directives in focus argument are sanitized into concise concept names."""
    agent = SocraticAgent(openai_client=MagicMock())
    citations = []

    # 1. Verbose prompt instruction with Table 3
    agent._process_and_register_visual_citation(
        content="| N | d_model |\n|---|---|\n| 6 | 512 |",
        meta={"page_number": 8, "title": "Attention Paper"},
        args={
            "page_number": 8,
            "focus": "Table 3: transcribe all contents, values, row and column labels exactly as displayed",
        },
        all_citations=citations,
    )
    assert len(citations) == 1
    assert citations[0]["concept_name"] == "Table 3"

    # 2. Vietnamese prompt instruction with Bảng 2
    agent._process_and_register_visual_citation(
        content="| BLEU |\n|---|\n| 28.4 |",
        meta={"page_number": 9, "title": "Attention Paper"},
        args={
            "page_number": 9,
            "focus": "Bảng 2: trích xuất toàn bộ số liệu BLEU chính xác",
        },
        all_citations=citations,
    )
    assert len(citations) == 2
    assert citations[1]["concept_name"] == "Bảng 2"
