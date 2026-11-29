"""Offline regression tests for Task 6 format locks, memory helpers, reranker retry, and pool reset."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

import httpx
from api.services import openai_client_factory
from api.services.conversation_memory_service import (
    is_pure_constraint_update_message,
    strip_turn_local_citations,
)
from api.services.semantic_reranker_service import SemanticRerankerService
from api.services.session_chat_service import (
    _build_multi_paper_synthesis_note,
    _resolve_active_format_lock,
)


def test_resolve_active_format_lock_handles_no_markdown_and_english_switches() -> None:
    """Plain-text and 'no markdown' switches must override superseded Markdown tables."""
    assert _resolve_active_format_lock(["Format output as no markdown"]) == "plain_bullets"
    assert _resolve_active_format_lock(["Use plain text, no markdown"]) == "plain_bullets"
    assert (
        _resolve_active_format_lock(["Switch from markdown table to concise bullet list"])
        == "plain_bullets"
    )
    assert (
        _resolve_active_format_lock(["Chuyển từ bảng markdown sang concise bullet list"])
        == "plain_bullets"
    )
    assert (
        _resolve_active_format_lock(["Switch from bullet list to markdown table"])
        == "markdown_table"
    )
    assert (
        _resolve_active_format_lock(
            [
                "Format: markdown table",
                "Now switch to plain text, no markdown",
            ]
        )
        == "plain_bullets"
    )

    plain_multi = _build_multi_paper_synthesis_note("plain_bullets")
    assert "NO headings or tables" in plain_multi
    assert "### Paper Title" not in plain_multi
    assert "overview table" not in plain_multi

    default_multi = _build_multi_paper_synthesis_note(None)
    assert "### Paper Title" in default_multi
    assert "alongside alongside" not in default_multi


def test_strip_turn_local_citations_and_pure_constraint_update_classifier() -> None:
    """Historical citation markers strip cleanly; constraint-only detector distinguishes tasks."""
    cleaned = strip_turn_local_citations(
        "Transformer [Cite:1|Vaswani] cuts steps [Cite:2] and matches [cit_3]."
    )
    assert cleaned == "Transformer cuts steps and matches."

    assert is_pure_constraint_update_message(
        "Update hardware constraint from FP16 24GB to INT8 16GB and format to concise bullet list."
    )
    assert is_pure_constraint_update_message("Đổi sang tiếng Việt và giữ ký hiệu Q, K, V.")
    assert not is_pure_constraint_update_message(
        "Explain how KV-cache waste affects throughput on INT8 16GB?"
    )
    assert not is_pure_constraint_update_message(
        "So sánh FlashAttention-2 và PagedAttention trên A100."
    )


def test_cohere_rerank_retries_429_and_recovers() -> None:
    """Cohere reranker retries HTTP 429 with bounded backoff before succeeding."""
    attempts = 0

    def _fake_post(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        req = httpx.Request("POST", "https://api.cohere.com/v2/rerank")
        if attempts < 3:
            return httpx.Response(429, request=req, json={"message": "rate limited"})
        return httpx.Response(
            200,
            request=req,
            json={
                "results": [
                    {"index": 1, "relevance_score": 0.91},
                    {"index": 0, "relevance_score": 0.42},
                ]
            },
        )

    fake_http = MagicMock()
    fake_http.__enter__.return_value = fake_http
    fake_http.__exit__.return_value = False
    fake_http.post.side_effect = _fake_post

    svc = SemanticRerankerService()
    candidates = [{"chunk_id": "a", "content": "alpha"}, {"chunk_id": "b", "content": "beta"}]

    with (
        patch("api.services.semantic_reranker_service.settings.ENVIRONMENT", "development"),
        patch("api.services.semantic_reranker_service.settings.COHERE_API_KEY", "test-cohere-key"),
        patch("api.services.semantic_reranker_service.httpx.Client", return_value=fake_http),
        patch("api.services.semantic_reranker_service.time.sleep") as mock_sleep,
    ):
        ranked = svc._rerank_with_cohere("beta", candidates)

    assert attempts == 3
    assert mock_sleep.call_count == 2
    assert ranked is not None
    assert [item["chunk_id"] for item in ranked] == ["b", "a"]


def test_reset_async_pool_if_stale_clears_cached_clients_on_new_loop() -> None:
    """Switching asyncio.run event loops resets stale pooled AsyncOpenAI & httpx clients."""
    old_loop = asyncio.new_event_loop()
    new_loop = asyncio.new_event_loop()
    try:
        openai_client_factory._ASYNC_CLIENTS[("fp", "https://api.openai.com/v1", 60.0)] = (
            MagicMock()
        )
        openai_client_factory._SHARED_ASYNC_HTTP = httpx.AsyncClient()
        openai_client_factory._SHARED_ASYNC_LOOP = old_loop

        async def _check() -> None:
            resolved = openai_client_factory._reset_async_pool_if_stale()
            assert resolved is asyncio.get_running_loop()

        new_loop.run_until_complete(_check())
        assert openai_client_factory._ASYNC_CLIENTS == {}
        assert openai_client_factory._SHARED_ASYNC_HTTP is None
        assert openai_client_factory._SHARED_ASYNC_LOOP is None
    finally:
        old_loop.close()
        new_loop.close()
