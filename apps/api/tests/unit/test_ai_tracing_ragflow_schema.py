"""Unit tests for Langfuse 16-field RAGFlow schema formatter and traced HTTP helper."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from api.services.ai_tracing_service import (
    AITracingService,
    format_ragflow_chunks,
    format_ragflow_retrieval_io,
    traced_post,
)


def test_format_ragflow_chunks_contains_all_16_fields():
    raw_chunks = [
        {
            "chunk_id": "c1",
            "document_id": "d1",
            "document_title": "Paper A",
            "page_number": 3,
            "content": "Scaled Dot-Product Attention",
            "bounding_boxes": [[0.1, 0.2, 0.8, 0.4, 3]],
            "cosine_sim": 0.85,
            "fts_score": 0.60,
            "rerank_score": 0.90,
        }
    ]
    formatted = format_ragflow_chunks(raw_chunks, kb_id="sess_1", kb_name="Transformer Session")
    assert len(formatted) == 1
    item = formatted[0]
    expected_fields = [
        "chunk_id",
        "doc_id",
        "doc_type_kwd",
        "docnm_kwd",
        "image_id",
        "important_kwd",
        "kb_id",
        "kb_name",
        "mom_id",
        "page_citation",
        "positions",
        "content_ltks",
        "content_with_weight",
        "similarity",
        "term_similarity",
        "vector_similarity",
    ]
    for field in expected_fields:
        assert field in item, f"Missing field: {field}"
    assert len(item.keys()) == 16
    assert item["chunk_id"] == "c1"
    assert item["doc_id"] == "d1"
    assert item["doc_type_kwd"] == "academic_paper"
    assert item["docnm_kwd"] == "Paper A"
    assert item["kb_id"] == "sess_1"
    assert item["kb_name"] == "Transformer Session"
    assert item["page_citation"] == [3]
    assert item["positions"] == [[0.1, 0.2, 0.8, 0.4, 3]]
    assert item["content_ltks"] == "scaled dot product attention"
    assert item["content_with_weight"] == "Title: Paper A\n\nScaled Dot-Product Attention"
    assert item["vector_similarity"] == 0.85
    assert item["term_similarity"] == 0.60
    assert item["similarity"] == 0.90


def test_format_ragflow_chunks_empty_and_default_handling():
    # Empty list
    assert format_ragflow_chunks([]) == []

    # Chunk with empty dict
    formatted = format_ragflow_chunks([{}], kb_id="kb_xyz", kb_name="Test KB")
    assert len(formatted) == 1
    item = formatted[0]
    assert item["chunk_id"] == ""
    assert item["doc_id"] == ""
    assert item["doc_type_kwd"] == "academic_paper"
    assert item["docnm_kwd"] == ""
    assert item["image_id"] == ""
    assert item["important_kwd"] == []
    assert item["kb_id"] == "kb_xyz"
    assert item["kb_name"] == "Test KB"
    assert item["mom_id"] == ""
    assert item["page_citation"] == []
    assert item["positions"] == []
    assert item["content_ltks"] == ""
    assert item["content_with_weight"] == ""
    assert item["similarity"] == 0.0
    assert item["term_similarity"] == 0.0
    assert item["vector_similarity"] == 0.0


def test_format_ragflow_chunks_fallbacks_and_bounding_boxes():
    raw_chunks = [
        {
            "id": "chunk_99",
            "doc_id": "doc_99",
            "chunk_type": "survey_review",
            "title": "Deep Learning Survey",
            "image_id": "img_01",
            "important_kwd": ["neural network", "attention"],
            "section_heading": "Section 4.1 Architectures",
            "positions": [[10, 20, 100, 200, 7]],
            "content": "Various transformer architectures were surveyed.",
            "max_cosine_sim": 0.77123,
            "fts_rank": 0.55123,
            "rrf_score": 0.88123,
        }
    ]
    formatted = format_ragflow_chunks(raw_chunks)
    item = formatted[0]
    assert item["chunk_id"] == "chunk_99"
    assert item["doc_id"] == "doc_99"
    assert item["doc_type_kwd"] == "survey_review"
    assert item["docnm_kwd"] == "Deep Learning Survey"
    assert item["image_id"] == "img_01"
    assert item["important_kwd"] == ["neural network", "attention"]
    assert item["mom_id"] == "Section 4.1 Architectures"
    assert item["page_citation"] == [7]  # Extracted from 5th element of positions
    assert item["vector_similarity"] == 0.7712
    assert item["term_similarity"] == 0.5512
    assert item["similarity"] == 0.8812
    assert (
        item["content_with_weight"]
        == "Title: Deep Learning Survey\n# Section 4.1 Architectures\n\nVarious transformer architectures were surveyed."
    )


def test_format_ragflow_retrieval_io():
    question = "What is scaled dot-product attention?"
    chunks = [
        {
            "chunk_id": "c1",
            "document_title": "Attention Paper",
            "content": "Scaled Dot-Product Attention equation",
            "rerank_score": 0.95,
        }
    ]
    inp, out = format_ragflow_retrieval_io(
        question=question,
        chunks=chunks,
        kb_id="kb_1",
        kb_name="Attention KB",
        elapsed_ms=45.2,
    )

    assert inp["url"] == "internal://pgvector-ragflow/v1/retrieval"
    assert inp["app_id"] == "verischolar-rag"
    assert inp["dataset_version"] == "Live"
    assert inp["timeout_ms"] == 2500
    assert inp["payload"]["question"] == question
    assert inp["payload"]["rerank_id"] == "flashrank-ms-marco-MiniLM-L-12-v2"

    assert out["status_code"] == 200
    assert out["elapsed_ms"] == 45.2
    assert out["body"]["code"] == 0
    assert out["body"]["data"]["total"] == 1
    assert len(out["body"]["data"]["chunks"]) == 1
    assert out["body"]["data"]["chunks"][0]["chunk_id"] == "c1"
    assert out["body"]["data"]["chunks"][0]["kb_id"] == "kb_1"


def test_ai_tracing_service_exposes_ragflow_methods():
    service = AITracingService(enabled=False)
    # Check both class-level/static and instance-level calls
    assert hasattr(AITracingService, "format_ragflow_chunks")
    assert hasattr(service, "format_ragflow_chunks")
    assert hasattr(AITracingService, "format_ragflow_retrieval_io")
    assert hasattr(service, "format_ragflow_retrieval_io")

    chunks = [{"chunk_id": "abc", "content": "hello world"}]
    res = service.format_ragflow_chunks(chunks, kb_id="k1")
    assert len(res) == 1
    assert res[0]["chunk_id"] == "abc"
    assert res[0]["content_ltks"] == "hello world"


@pytest.mark.asyncio
async def test_traced_post_success_records_child_span():
    # Setup mock HTTP client
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"code": 0, "result": "ok"}
    mock_response.text = '{"code": 0, "result": "ok"}'

    mock_client = AsyncMock()
    mock_client.post.return_value = mock_response

    # Setup mock parent span
    mock_child_span = MagicMock()
    mock_child_span.__enter__.return_value = mock_child_span
    mock_child_span.__exit__.return_value = False

    mock_parent_span = MagicMock()
    mock_parent_span.span.return_value = mock_child_span

    url = "https://api.openai.com/v1/chat/completions"
    headers = {"Authorization": "Bearer sk-test-key", "Content-Type": "application/json"}
    payload = {"model": "gpt-4o", "messages": [{"role": "user", "content": "Hi"}]}

    resp = await traced_post(
        mock_client,
        url=url,
        headers=headers,
        json_payload=payload,
        parent_span=mock_parent_span,
        timeout=10.0,
    )

    assert resp == mock_response
    mock_client.post.assert_awaited_once_with(
        url,
        headers=headers,
        json=payload,
        timeout=10.0,
    )

    # Check that mock_parent_span.span was called with "POST"
    mock_parent_span.span.assert_called_once()
    call_args, call_kwargs = mock_parent_span.span.call_args
    assert call_kwargs.get("name") == "POST" or (call_args and call_args[0] == "POST")

    # Check that child span recorded input and output
    mock_child_span.set_output.assert_called_once()
    out_payload = mock_child_span.set_output.call_args[0][0]
    assert out_payload["status_code"] == 200
    assert "elapsed_ms" in out_payload
    assert out_payload["url"] == url
    assert out_payload["body"] == {"code": 0, "result": "ok"}


@pytest.mark.asyncio
async def test_traced_post_error_records_child_span_and_reraises():
    mock_client = AsyncMock()
    mock_client.post.side_effect = RuntimeError("Connection timeout")

    mock_child_span = MagicMock()
    mock_child_span.__enter__.return_value = mock_child_span
    mock_child_span.__exit__.return_value = False

    mock_parent_span = MagicMock()
    mock_parent_span.span.return_value = mock_child_span

    url = "https://api.openai.com/v1/chat/completions"
    payload = {"query": "fail"}

    with pytest.raises(RuntimeError, match="Connection timeout"):
        await traced_post(
            mock_client,
            url=url,
            json_payload=payload,
            parent_span=mock_parent_span,
        )

    # Child span should have recorded error in output
    mock_child_span.set_output.assert_called_once()
    out_payload = mock_child_span.set_output.call_args[0][0]
    assert out_payload["status_code"] == 500
    assert "Connection timeout" in out_payload["error"]


@pytest.mark.asyncio
async def test_traced_post_without_parent_span():
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"ok": True}

    mock_client = AsyncMock()
    mock_client.post.return_value = mock_response

    resp = await traced_post(
        mock_client,
        url="https://example.com/api",
        json_payload={"x": 1},
        parent_span=None,
    )
    assert resp == mock_response
    mock_client.post.assert_awaited_once()


@pytest.mark.asyncio
async def test_traced_post_positional_arguments_and_usage_extraction():
    """Verify positional invocation `traced_post(client, url, headers, payload, span)` and usage extraction."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "code": 0,
        "choices": [{"message": {"content": "Answer"}}],
        "usage": {
            "prompt_tokens": 15,
            "completion_tokens": 42,
            "total_tokens": 57,
            "reasoning_tokens": 5,
        },
    }
    mock_response.text = '{"code": 0}'

    mock_client = AsyncMock()
    mock_client.post.return_value = mock_response

    mock_child_span = MagicMock()
    mock_child_span.__enter__.return_value = mock_child_span
    mock_child_span.__exit__.return_value = False

    mock_parent_span = MagicMock()
    mock_parent_span.span.return_value = mock_child_span

    url = "https://api.openai.com/v1/chat/completions"
    headers = {"Authorization": "Bearer sk-test-key"}
    payload = {"model": "gpt-4o", "messages": [{"role": "user", "content": "Query"}]}

    # Positional call: traced_post(client, url, headers, payload, span)
    resp = await traced_post(mock_client, url, headers, payload, mock_parent_span)

    assert resp == mock_response
    # Verify span was NOT forwarded into client.post kwargs
    mock_client.post.assert_awaited_once_with(url, headers=headers, json=payload)

    # Verify set_usage was called on child span and parent span
    mock_child_span.set_usage.assert_called_once_with(
        prompt_tokens=15,
        completion_tokens=42,
        total_tokens=57,
        reasoning_tokens=5,
    )
    mock_parent_span.set_usage.assert_called_once_with(
        prompt_tokens=15,
        completion_tokens=42,
        total_tokens=57,
        reasoning_tokens=5,
    )

    # Verify usage is included in out_payload
    mock_child_span.set_output.assert_called_once()
    out_payload = mock_child_span.set_output.call_args[0][0]
    assert out_payload["usage"] == {
        "prompt_tokens": 15,
        "completion_tokens": 42,
        "total_tokens": 57,
        "reasoning_tokens": 5,
    }


@pytest.mark.asyncio
async def test_traced_post_keyword_span_argument_compatibility():
    """Verify `span=` keyword argument is accepted and not forwarded to client.post."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"ok": True}

    mock_client = AsyncMock()
    mock_client.post.return_value = mock_response

    mock_child_span = MagicMock()
    mock_child_span.__enter__.return_value = mock_child_span
    mock_child_span.__exit__.return_value = False

    mock_span = MagicMock()
    mock_span.span.return_value = mock_child_span

    url = "https://example.com/chat"
    payload = {"data": "test"}

    resp = await traced_post(
        mock_client,
        url=url,
        json_payload=payload,
        span=mock_span,
        timeout=5.0,
    )

    assert resp == mock_response
    # Verify neither span nor parent_span passed into client.post
    mock_client.post.assert_awaited_once_with(url, json=payload, timeout=5.0)
    mock_span.span.assert_called_once()


@pytest.mark.asyncio
async def test_ai_tracing_service_traced_post_supports_positional_and_span_keyword():
    """Verify AITracingService.traced_post supports positional arguments and `span=` keyword."""
    service = AITracingService(enabled=False)

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"ok": True}

    mock_client = AsyncMock()
    mock_client.post.return_value = mock_response

    mock_span = MagicMock()
    mock_child = MagicMock()
    mock_child.__enter__.return_value = mock_child
    mock_child.__exit__.return_value = False
    mock_span.span.return_value = mock_child

    # 1. With span keyword
    await service.traced_post(
        mock_client,
        "https://example.com/1",
        headers={"h": "1"},
        json_payload={"p": 1},
        span=mock_span,
    )
    mock_client.post.assert_awaited_with("https://example.com/1", headers={"h": "1"}, json={"p": 1})

    # 2. Positional
    mock_client.reset_mock()
    await service.traced_post(
        mock_client,
        "https://example.com/2",
        {"h": "2"},
        {"p": 2},
        mock_span,
    )
    mock_client.post.assert_awaited_with("https://example.com/2", headers={"h": "2"}, json={"p": 2})
